#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$role = '04_Pyecharts图表'
$remote = 'https://github.com/zheng-honghua/py-.git'
$repo = 'zheng-honghua/py-'
$branch = 'main'
$cache = Join-Path $PSScriptRoot '.github-upload'
$worktree = Join-Path $cache 'worktree'
$lock = Join-Path $cache 'run.lock'

function Find-Program([string]$Name, [string[]]$Candidates) {
    $command = Get-Command -Name $Name -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($command) { return $command.Path }
    foreach ($path in $Candidates) {
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
    }
}

function Get-OrInstallProgram([string]$Name, [string]$Package, [string[]]$Candidates, [string]$Site) {
    $path = Find-Program $Name $Candidates
    if ($path) { return $path }
    $winget = Find-Program 'winget' @()
    if (-not $winget) {
        throw "找不到 $Name 和 WinGet。请从 $Site 安装 $Name，再双击脚本。"
    }
    Write-Host "正在通过 WinGet 安装 $Name。如系统弹出安装窗口，请按提示完成。"
    & $winget install --id $Package --exact --source winget --accept-package-agreements --accept-source-agreements |
        Out-Host
    $installCode = $LASTEXITCODE
    $env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'),
        [Environment]::GetEnvironmentVariable('Path', 'User')) -join [IO.Path]::PathSeparator
    $path = Find-Program $Name $Candidates
    if (-not $path) {
        throw "安装后找不到 $Name（WinGet 退出码 $installCode）。完成安装后请关闭本窗口并重新双击。下载地址 $Site"
    }
    return $path
}

function Invoke-RepoGit([string[]]$GitArguments) {
    & $git -C $worktree @GitArguments
    if ($LASTEXITCODE -ne 0) { throw "Git 命令失败（退出码 $LASTEXITCODE）。请查看上面的 Git 输出。" }
}

function Copy-Submission([string]$Source, [string]$Target) {
    if (Test-Path -LiteralPath $Target) {
        $existing = Get-Item -LiteralPath $Target -Force
        if (-not $existing.PSIsContainer -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "无法复制到非普通目录 $Target"
        }
    }
    [void][IO.Directory]::CreateDirectory($Target)
    foreach ($item in Get-ChildItem -LiteralPath $Source -Force) {
        if ($item.Name -in @('.github-upload', '.git', '.DS_Store', 'Thumbs.db', '__pycache__',
                '.venv', '.env', 'id_ed25519', 'id_rsa') -or
            $item.Name -like '.env.*' -or $item.Name -like '*.pem' -or $item.Name -like '*.key' -or
            ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            continue
        }
        $itemTarget = Join-Path $Target $item.Name
        if ($item.PSIsContainer) {
            Copy-Submission $item.FullName $itemTarget
        } else {
            if (Test-Path -LiteralPath $itemTarget) {
                $old = Get-Item -LiteralPath $itemTarget -Force
                if ($old.PSIsContainer -or ($old.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    throw "目标已存在不同类型的路径 $itemTarget"
                }
            }
            Copy-Item -LiteralPath $item.FullName -Destination $itemTarget -Force
        }
    }
}

function Start-Upload {
    $programDirs = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramW6432) |
        Where-Object { $_ } | Select-Object -Unique
    $gitPaths = @($programDirs | ForEach-Object { Join-Path $_ 'Git\cmd\git.exe' })
    $ghPaths = @($programDirs | ForEach-Object { Join-Path $_ 'GitHub CLI\gh.exe' })
    if ($env:LOCALAPPDATA) {
        $gitPaths += Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd\git.exe'
        $ghPaths += Join-Path $env:LOCALAPPDATA 'Programs\GitHub CLI\gh.exe'
        $ghPaths += Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\gh.exe'
    }
    $git = Get-OrInstallProgram 'git' 'Git.Git' $gitPaths 'https://git-scm.com/download/win'
    $gh = Get-OrInstallProgram 'gh' 'GitHub.cli' $ghPaths 'https://cli.github.com/'
    $env:Path = @((Split-Path -Parent $gh), $env:Path) -join [IO.Path]::PathSeparator
    Remove-Item Env:GIT_DIR, Env:GIT_WORK_TREE, Env:GIT_INDEX_FILE -ErrorAction SilentlyContinue
    $env:GH_HOST = 'github.com'

    & $gh auth status --hostname github.com
    if ($LASTEXITCODE -ne 0) {
        Write-Host '请在浏览器中授权自己的 GitHub 账号。'
        & $gh auth login --hostname github.com --web --git-protocol https
        if ($LASTEXITCODE -ne 0) { throw 'GitHub 登录未完成，请重新运行。' }
    }
    $identity = & $gh api --hostname github.com user --jq '[.login, .id] | @tsv'
    if ($LASTEXITCODE -ne 0 -or -not $identity) { throw '无法读取 GitHub 账号。' }
    $login, $accountId = $identity -split "`t", 2
    if (-not $login -or $accountId -notmatch '^\d+$') { throw 'GitHub 账号返回值有误。' }
    $canPush = & $gh api --hostname github.com "repos/$repo" --jq '.permissions.push // false'
    if ($LASTEXITCODE -ne 0 -or $canPush -cne 'true') {
        throw "无法确认 $login 对 $repo 的写权限。请接受仓库邀请并用有写权限的账号登录。"
    }
    Write-Host "账号 $login 将提交 $role 到 $repo 的 $branch 分支。"
    $env:GIT_TERMINAL_PROMPT = '0'
    $credential = @('-c', 'credential.helper=', '-c', 'credential.https://github.com.helper=',
        '-c', 'credential.https://github.com.helper=!gh auth git-credential')

    [void][IO.Directory]::CreateDirectory($cache)
    try {
        New-Item -Path $lock -ItemType Directory -ErrorAction Stop | Out-Null
    } catch {
        throw "无法锁定此目录，可能有另一个上传进程。上次若异常退出，可在确认没有上传进程后移除 $lock。"
    }
    try {
        if (-not (Test-Path -LiteralPath (Join-Path $worktree '.git') -PathType Container)) {
            & $git init --quiet $worktree
            if ($LASTEXITCODE -ne 0) { throw '无法初始化本地 Git 仓库。' }
            Invoke-RepoGit @('remote', 'add', 'origin', $remote)
        }
        $fetchUrls = @(Invoke-RepoGit @('remote', 'get-url', '--all', 'origin'))
        $pushUrls = @(Invoke-RepoGit @('remote', 'get-url', '--push', '--all', 'origin'))
        if ($fetchUrls.Count -ne 1 -or $fetchUrls[0] -cne $remote -or
            $pushUrls.Count -ne 1 -or $pushUrls[0] -cne $remote) {
            throw "本地上传工作区的 origin 与预期仓库不同：$worktree"
        }
        Invoke-RepoGit @('config', '--local', 'core.autocrlf', 'false')
        $workingChanges = @(Invoke-RepoGit @('status', '--porcelain', '--untracked-files=all'))
        if ($workingChanges.Count) { throw "本地上传工作区有未提交改动，请核对 $worktree。" }

        $lastBase = ''
        for ($attempt = 1; $attempt -le 5; $attempt++) {
            Invoke-RepoGit ($credential + @('fetch', '--quiet', 'origin', "+refs/heads/${branch}:refs/remotes/origin/$branch"))
            $base = Invoke-RepoGit @('rev-parse', "refs/remotes/origin/$branch")
            if ($lastBase) {
                if ($base -eq $lastBase) { throw '远端分支未变化，请查看上面的推送错误，并确认 main 允许直接推送。' }
                Invoke-RepoGit @('merge-base', '--is-ancestor', $lastBase, $base)
                & $git -C $worktree diff --quiet $lastBase $base -- $role
                if ($LASTEXITCODE -ne 0) { throw '远端有同一成员目录的新改动，请核对后再次运行。' }
                Write-Host "main 已更新，正在基于新版本重试 ($attempt/5)…"
            }
            Invoke-RepoGit @('checkout', '--quiet', '--detach', $base)
            Copy-Submission $PSScriptRoot (Join-Path $worktree $role)
            Invoke-RepoGit @('add', '-A', '--', $role)
            if (Test-Path -LiteralPath (Join-Path $PSScriptRoot '上传到GitHub.command') -PathType Leaf) {
                # Windows 上没有 Unix 可执行位，入库时保留 Mac 启动器的模式。
                Invoke-RepoGit @('update-index', '--chmod=+x', '--', "$role/上传到GitHub.command")
            }
            & $git -C $worktree diff --cached --quiet -- $role
            if ($LASTEXITCODE -eq 0) {
                Write-Host "此目录没有待提交的变化。仓库 https://github.com/$repo/tree/$branch"
                return
            }
            if ($LASTEXITCODE -ne 1) { throw '无法检查待提交的文件。' }
            Invoke-RepoGit @('-c', "user.name=$login", '-c', "user.email=${accountId}+${login}@users.noreply.github.com",
                'commit', '-m', "提交 $role")
            Invoke-RepoGit @('update-ref', 'refs/heads/last-upload', 'HEAD')
            & $git -C $worktree @credential push origin "HEAD:refs/heads/$branch"
            if ($LASTEXITCODE -eq 0) {
                $commit = Invoke-RepoGit @('rev-parse', 'HEAD')
                Write-Host "上传成功。提交链接 https://github.com/$repo/commit/$commit" -ForegroundColor Green
                return
            }
            $lastBase = $base
        }
        throw "连续五次推送未完成。本地提交已保存在 $worktree 的 last-upload 分支。"
    } finally {
        Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
    }
}

try {
    Start-Upload
    exit 0
} catch {
    Write-Host ("错误 " + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
