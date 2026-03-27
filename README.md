# Voice Record Agent

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-Required-007808?logo=ffmpeg&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6?logo=windows&logoColor=white)
![PowerShell](https://img.shields.io/badge/PowerShell-7-5391FE?logo=powershell&logoColor=white)
![VB-Cable](https://img.shields.io/badge/VB--Cable-Loopback-orange)

Minimal ASCII CLI for recording playback audio on Windows with `FFmpeg` and `VB-Cable`.

![Terminal Preview](docs/terminal-preview.svg)

## What It Does

- records audio playing on your device through `VB-Cable`
- auto-switches playback to `CABLE Input` when you choose `Record`
- captures from `CABLE Output`
- asks where to save the recording in the terminal
- restores your previous playback device after recording

## Stack

- Python
- FFmpeg
- PowerShell 7
- AudioDeviceCmdlets
- VB-Cable

## Quick Start

```powershell
cd D:\clone-voice-ai\voice-record-agent
make run
```

Main commands:

```powershell
make run
make record
make list
make delete TARGET=latest
make devices
```

## Output

Recordings are saved in the folder you choose in the terminal.

Default output folder:

```text
output/
```

## Requirements

- Windows 10 or 11
- FFmpeg installed and available in `PATH`
- PowerShell 7
- `AudioDeviceCmdlets` PowerShell module
- VB-Cable installed

## Disclaimer

This project is made for learning, testing, and local automation purposes.

I am not responsible for unethical, illegal, or abusive use of this tool.

## Ownership

All rights reserved to Mohamed Amine Ammar.

## Contributing

If you want to contribute, open an issue or send a pull request.

