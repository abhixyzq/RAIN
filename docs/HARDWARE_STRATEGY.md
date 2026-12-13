# RAIN — Hardware Strategy

## 1. Execution Profiles
RAIN classifies the host into one of four deterministic execution profiles:

| Profile | Criteria | Media & Proxy Strategy | AI Inference Strategy |
| :--- | :--- | :--- | :--- |
| **`cpu_only`** | No supported GPU acceleration detected | Software decode/encode (`libx264` ultrafast), mandatory 720p proxies | Quantized GGUF (`Q4_K_M`, <= 3B–4B params), CPU ONNX, Faster-Whisper `tiny`/`base` |
| **`integrated_gpu`** | Intel Iris Xe / UHD or AMD Radeon iGPU (shared RAM) | FFmpeg QSV / D3D11VA hardware decode/encode, 720p–1080p proxies | OpenVINO EP on iGPU + CPU fallback, <= 7B quantized GGUF if >= 16 GB RAM |
| **`dedicated_gpu`** | Discrete GPU (NVIDIA/AMD/Intel Arc) with 4–12 GB VRAM | NVENC/AMF/QSV hardware pipeline, optional proxies for 4K+ | FP16/INT8 vision models, 7B–14B quantized LLMs, Whisper `small`/`medium` |
| **`workstation`** | Discrete GPU >= 16 GB VRAM & >= 32 GB system RAM | Full-res hardware decode/encode, multi-stream timelines | Local SDXL/FLUX/video-gen (where VRAM permits), large multimodal models |

## 2. Current Host Assessment
- **CPU:** 13th Gen Intel Core i5-1335U (12 logical processors)
- **RAM:** 15.69 GB total (~4.0 GB free at baseline inspection)
- **GPU:** Intel Iris Xe Graphics (Integrated, shared system memory, no CUDA)
- **Selected Profile:** `integrated_gpu`
- **Key Constraints:**
  - Heavy diffusion video/image generation (Wan, LTX-Video, FLUX.1) is **not feasible** at native precision and is marked unsupported on this profile.
  - Proxy workflows (`<= 1280px` width) and lazy model loading are **mandatory** to stay within the 15.69 GB shared memory envelope.
  - FFmpeg QSV (`--enable-libvpl`) and D3D11VA are available for fast hardware-accelerated video transcoding.
