# Remote Whisper ASR

Run speech recognition on a **separate GPU machine** and have LiveTranslate talk
to it over HTTP. Useful when the PC running LiveTranslate has no NVIDIA GPU
but has access to a GPU machine on the LAN. Local SenseVoice Small on CPU
is also an option for supported languages.

```
LiveTranslate (this PC) ──HTTP──> asr_server.py (GPU machine) ──> faster-whisper / CUDA
      RemoteASREngine              /transcribe, /health
```

## 1. On the GPU machine — run the server

Requires Python 3.10+ and an NVIDIA GPU.

```bash
pip install faster-whisper fastapi uvicorn numpy

python asr_server.py --host 0.0.0.0 --port 8765 \
    --model large-v3 --device cuda --compute-type float16
```

`--model` accepts any faster-whisper size: `tiny`, `base`, `small`, `medium`,
`large-v3`. On an 8 GB card, `large-v3` (float16) uses ~4 GB and is the most
accurate; `medium` is a lighter option. The model downloads from Hugging Face on
first run.

When the log shows `Uvicorn running on http://0.0.0.0:8765`, it's ready:

```bash
curl http://localhost:8765/health      # {"status":"ok","model":"large-v3"}
```

### CUDA libraries

CTranslate2 (faster-whisper's backend) needs the CUDA 12 cuBLAS + cuDNN 9
libraries on the library path. If you hit `Library libcublas.so.12 is not found`:

```bash
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
export LD_LIBRARY_PATH=`python3 -c 'import os, nvidia.cublas.lib, nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))'`
```

(or use a system CUDA toolkit install).

### Slow model download?

Set a Hugging Face mirror before launching:

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### Run as a service (optional, Linux/systemd)

So the server starts on boot and restarts on failure:

```ini
# /etc/systemd/system/asr.service
[Unit]
Description=LiveTranslate Remote ASR Server
After=network-online.target

[Service]
User=youruser
WorkingDirectory=/home/youruser
Environment=HF_ENDPOINT=https://hf-mirror.com
ExecStart=/usr/bin/python3 -u /home/youruser/asr_server.py --host 0.0.0.0 --port 8765 --model large-v3 --device cuda --compute-type float16
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now asr.service
journalctl -u asr.service -f          # follow logs
```

## 2. In LiveTranslate — point at the server

1. Open **Models & Audio → VAD / ASR**.
2. Set **ASR engine** to **Remote Whisper (remote GPU server)**.
3. Enter the address in **Remote ASR Server URL**, e.g. `http://192.168.1.10:8765`.

Recognition now runs on the GPU machine; no local ASR model download is needed.
Translation still uses whatever model is configured in the Translation tab.

## HTTP API

| Method | Path | Body | Response |
|--------|------|------|----------|
| `POST` | `/transcribe` | `[uint32 lang_len][lang bytes][float32 PCM 16 kHz mono]` | `{"text", "language", "elapsed"}` |
| `GET`  | `/health` | — | `{"status": "ok", "model": "..."}` |

`lang_len` + `lang` is an optional language hint (e.g. `de`); send length `0` (or
`auto`) to let Whisper auto-detect.


## Health checks do not verify inference

**Test connection** calls `/health` only; it sends no audio and does not activate
the typed configuration. A successful check does not prove `/transcribe` can
complete. The server serializes transcription, so a blocked inference job can
queue later requests while health still responds.

The client uses a 5-second connect timeout and a default 120-second transcription
read timeout. This is a failure limit, not a real-time latency target. On inference
timeout, inspect server logs and CPU/GPU load before reconnecting. A client timeout
does not cancel the server-side job. The UI distinguishes inference timeout from
network connection failure.

`"text": null` is a valid no-speech result and keeps the client ready. Malformed
responses and failed requests still mark the connection unavailable.

### 中文排查

“测试连接”仅验证 `/health`，不验证识别推理。健康检查成功但识别超时，应检查
服务端推理日志、请求排队和 CPU/GPU 负载；重复健康检查不能解决推理阻塞。
客户端默认推理等待 120 秒，连接建立限时 5 秒，超时不取消服务端任务。
`text: null` 为空识别结果，不再造成断线。可切换本地 **FunASR → SenseVoice Small
→ cpu**，点击“启动本地 ASR”，就绪后再“开始翻译”。
