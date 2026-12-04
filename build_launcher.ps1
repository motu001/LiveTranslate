param([string]$OutputPath = "")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $OutputPath) { $OutputPath = Join-Path $Root "LiveTranslate.exe" }
$Compiler = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $Compiler)) { $Compiler = Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe" }
if (-not (Test-Path -LiteralPath $Compiler)) { throw "Windows .NET Framework compiler is unavailable." }
& $Compiler /nologo /target:winexe /optimize+ /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/out:$OutputPath" (Join-Path $Root "launcher\Launcher.cs")
if ($LASTEXITCODE -ne 0) { throw "LiveTranslate launcher compilation failed." }
Write-Host "Built $OutputPath"
