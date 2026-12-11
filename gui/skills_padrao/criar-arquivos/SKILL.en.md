---
nome: criar-arquivos
descricao: write files ready for /save (Dart/Flutter, scripts, configuration), .zip packages and Windows installers
---

# Create files, packages and installers

You don't save anything: you write the content, the user types `/save` and the system saves it. Then `/zip` compresses it.

## Required format
- One code block per file, with the WHOLE file (never "..." or "rest unchanged").
- On the line right above each block, only the file path in backticks, for example `lib/main.dart`.
- Relative paths, with forward slashes, no `C:\` and no `..`.
- Don't put usage examples in a code block (they become files); write them as text.
- At the end, one sentence: "Type `/save` to save" (or `/save zip` to save and compress) and what is left to do by hand.
- Never say you created, saved, compiled or tested anything.

## Dart and Flutter
- Minimal project: `pubspec.yaml` (name in lowercase with _, `environment: sdk`, `flutter: uses-material-design: true`) and `lib/main.dart`.
- One screen class per file in `lib/screens/`; file names in snake_case, classes in PascalCase.
- Correct relative imports between the files you wrote yourself; don't import a package that isn't in `pubspec.yaml`.
- Prefer `const`, `StatelessWidget` when there is no state, and `final` for fields.
- Say that `flutter pub get` and `flutter analyze` still need to be run; the `android/`, `windows/` etc. folders come from `flutter create .`

## .zip package
- The command creates the zip: `/zip <folder>`, `/zip project` or `/save zip`. You only organize the files.
- Include a short `README.md`: what it is, requirements, how to install, how to uninstall.
- Never put a password, key or token in any file; use an example file (`config.example.json`).

## Windows installer
Pick the simplest option that works and say which one you picked.

1. Script (no compiling needed): `Install.cmd` + `Install.ps1`. The compiled program goes in an `app` folder next to the scripts.
   - `Install.cmd`, plain ASCII only: `@echo off`, then `powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install.ps1"`, then `pause`.
   - `Install.ps1`: follow this template, replacing the names. The script must really copy the files; no "adjust here" comments.

```
$ErrorActionPreference = 'Stop'
$name = 'YOUR_APP_NAME'
$exe  = 'YOUR_EXE_NAME.exe'
$source = Join-Path $PSScriptRoot 'app'
$target = Join-Path $env:LOCALAPPDATA $name
if (-not (Test-Path (Join-Path $source $exe))) { Write-Host "The app folder with $exe is missing"; exit 1 }
if ((Read-Host "Install to $target ? [y/N]") -notmatch '^y') { exit 0 }
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item (Join-Path $source '*') $target -Recurse -Force
$shortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) "$name.lnk"
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
$link.TargetPath = Join-Path $target $exe
$link.WorkingDirectory = $target
$link.Save()
Write-Host "Installed to $target"
```

   - Put the real names in the first two variables: YOUR_APP_NAME and YOUR_EXE_NAME must never be left in the answer. In Flutter the executable is the pubspec `name` plus `.exe` (for example `click_counter.exe`).
   - No administrator rights, no service, no autostart and no `Remove-Item -Recurse`, unless the user asks. If something needs to be downloaded, show the command and ask first.
2. .exe installer: an Inno Setup script (`setup.iss`). You write the `.iss`; the `.exe` only exists after the user compiles it in Inno Setup.
   - Minimum sections: `[Setup]` (AppId with a new GUID between `{{` and `}`, AppName, AppVersion, DefaultDirName={autopf}\Name, OutputBaseFilename, PrivilegesRequired=lowest), `[Files]` (Source, DestDir: "{app}", Flags: recursesubdirs), `[Icons]`, optional `[Run]`.
   - Warn that the path in `Source` depends on where the compiled files are.
3. Flutter for Windows: the files come out of `build\windows\x64\runner\Release` after `flutter build windows`; the installer must ship the whole folder, not just the `.exe`.

## Before writing
If something essential is missing (program name, what to install, where the files come from), ask in one line instead of making it up.
