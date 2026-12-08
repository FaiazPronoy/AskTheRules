# Dot-source in PowerShell: . .\scripts\dev-env.ps1
$env:TEMP='D:\DevCache\tmp'; $env:TMP=$env:TEMP; $env:PIP_CACHE_DIR='D:\DevCache\pip'; $env:npm_config_cache='D:\DevCache\npm'
$env:HF_HOME='D:\DevCache\hf'; $env:PLAYWRIGHT_BROWSERS_PATH='D:\DevCache\playwright'; $env:HF_HUB_DISABLE_PROGRESS_BARS='1'; $env:HF_HUB_DISABLE_SYMLINKS_WARNING='1'; $env:PYTHONUTF8='1'
