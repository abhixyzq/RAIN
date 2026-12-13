"""Unified Computer Vision Model & Capability Registry (Phase 07)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class VisualModelSpec(BaseModel):
    """Metadata, licensing, hardware fit, and real verification status for a CV backend."""

    model_id: str
    display_name: str
    task: Literal[
        "object_detection",
        "text_guided_detection",
        "image_segmentation",
        "video_segmentation",
        "point_tracking",
        "object_tracking",
        "depth_estimation",
        "ocr",
        "matting",
        "inpainting",
        "landmarks",
    ]
    backend: Literal["opencv_classical", "onnxruntime", "openvino", "mediapipe", "tesseract", "paddleocr", "cloud_vlm"]
    is_ai_model: bool
    source_url: str
    revision: str = "n/a"
    download_size_mb: float = 0.0
    estimated_ram_mb: float = 64.0
    software_license: str
    weight_license: str
    commercial_use_allowed: bool
    required_packages: list[str] = Field(default_factory=list)
    weights_path: str | None = None
    status: Literal["VERIFIED", "PARTIAL", "BLOCKED", "UNVERIFIED", "UNSUPPORTED_HARDWARE"] = "UNVERIFIED"
    status_reason: str = ""


class VisualModelRegistry:
    """Dynamic capability registry that probes actual runtimes and local weights without guessing."""

    def __init__(self, models_root: Path | None = None) -> None:
        self.models_root = models_root or Path("models/visual")
        self._specs: list[VisualModelSpec] = self._build_catalog()
        self.refresh_status()

    def _build_catalog(self) -> list[VisualModelSpec]:
        return [
            # Classical / Deterministic OpenCV backends (installed & runnable offline)
            VisualModelSpec(
                model_id="opencv_salience_motion_detector",
                display_name="OpenCV Salience & Motion Object Detector",
                task="object_detection",
                backend="opencv_classical",
                is_ai_model=False,
                source_url="https://opencv.org/",
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                commercial_use_allowed=True,
                required_packages=["cv2", "numpy"],
                estimated_ram_mb=48.0,
            ),
            VisualModelSpec(
                model_id="opencv_iou_appearance_mot",
                display_name="OpenCV IoU + HSV Appearance Multi-Object Tracker",
                task="object_tracking",
                backend="opencv_classical",
                is_ai_model=False,
                source_url="https://opencv.org/",
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                commercial_use_allowed=True,
                required_packages=["cv2", "numpy"],
                estimated_ram_mb=48.0,
            ),
            VisualModelSpec(
                model_id="opencv_lk_optical_flow",
                display_name="OpenCV Lucas-Kanade & ORB Feature/Planar Tracker",
                task="point_tracking",
                backend="opencv_classical",
                is_ai_model=False,
                source_url="https://opencv.org/",
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                commercial_use_allowed=True,
                required_packages=["cv2", "numpy"],
                estimated_ram_mb=48.0,
            ),
            VisualModelSpec(
                model_id="opencv_grabcut_chromakey",
                display_name="OpenCV GrabCut & Chroma-Key Classical Segmentation",
                task="image_segmentation",
                backend="opencv_classical",
                is_ai_model=False,
                source_url="https://opencv.org/",
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                commercial_use_allowed=True,
                required_packages=["cv2", "numpy"],
                estimated_ram_mb=64.0,
            ),
            VisualModelSpec(
                model_id="opencv_telea_inpaint",
                display_name="OpenCV Telea Static/Frame Inpainting",
                task="inpainting",
                backend="opencv_classical",
                is_ai_model=False,
                source_url="https://opencv.org/",
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                commercial_use_allowed=True,
                required_packages=["cv2", "numpy"],
                estimated_ram_mb=48.0,
            ),
            # Optional AI CV Models (require explicit approval before runtime/weight install)
            VisualModelSpec(
                model_id="rtdetr_l_onnx",
                display_name="RT-DETR-L (Apache-2.0 ONNX Object Detector)",
                task="object_detection",
                backend="onnxruntime",
                is_ai_model=True,
                source_url="https://huggingface.co/PekingU/rtdetr_r50vd",
                revision="main",
                download_size_mb=135.0,
                estimated_ram_mb=550.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["onnxruntime"],
                weights_path="rtdetr_l.onnx",
            ),
            VisualModelSpec(
                model_id="grounding_dino_tiny",
                display_name="Grounding DINO Tiny (Text-Guided Detection)",
                task="text_guided_detection",
                backend="onnxruntime",
                is_ai_model=True,
                source_url="https://huggingface.co/IDEA-Research/grounding-dino-tiny",
                revision="main",
                download_size_mb=680.0,
                estimated_ram_mb=1400.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["onnxruntime"],
                weights_path="grounding_dino_tiny.onnx",
            ),
            VisualModelSpec(
                model_id="sam2_1_hiera_tiny",
                display_name="SAM 2.1 Hiera Tiny (Video & Image Segmentation)",
                task="video_segmentation",
                backend="onnxruntime",
                is_ai_model=True,
                source_url="https://huggingface.co/facebook/sam2.1-hiera-tiny",
                revision="main",
                download_size_mb=155.0,
                estimated_ram_mb=950.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["onnxruntime"],
                weights_path="sam2_1_hiera_tiny.onnx",
            ),
            VisualModelSpec(
                model_id="depth_anything_v2_small_onnx",
                display_name="Depth Anything V2 Small (Monocular Relative Depth)",
                task="depth_estimation",
                backend="onnxruntime",
                is_ai_model=True,
                source_url="https://huggingface.co/depth-anything/Depth-Anything-V2-Small",
                revision="main",
                download_size_mb=99.0,
                estimated_ram_mb=450.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["onnxruntime"],
                weights_path="depth_anything_v2_vits.onnx",
            ),
            VisualModelSpec(
                model_id="rvm_mobilenetv3_onnx",
                display_name="Robust Video Matting MobileNetV3 (GPL-3.0)",
                task="matting",
                backend="onnxruntime",
                is_ai_model=True,
                source_url="https://github.com/PeterL1n/RobustVideoMatting",
                revision="v1.0.0",
                download_size_mb=15.0,
                estimated_ram_mb=320.0,
                software_license="GPL-3.0",
                weight_license="GPL-3.0",
                commercial_use_allowed=False,
                required_packages=["onnxruntime"],
                weights_path="rvm_mobilenetv3_fp32.onnx",
            ),
            VisualModelSpec(
                model_id="paddleocr_v4",
                display_name="PaddleOCR v4 / RapidOCR (English & Devanagari)",
                task="ocr",
                backend="paddleocr",
                is_ai_model=True,
                source_url="https://github.com/PaddlePaddle/PaddleOCR",
                revision="PP-OCRv4",
                download_size_mb=45.0,
                estimated_ram_mb=400.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["rapidocr_onnxruntime"],
                weights_path="ch_PP-OCRv4.onnx",
            ),
            VisualModelSpec(
                model_id="mediapipe_pose_face",
                display_name="MediaPipe Pose & Face Landmarks",
                task="landmarks",
                backend="mediapipe",
                is_ai_model=True,
                source_url="https://developers.google.com/mediapipe",
                revision="0.10",
                download_size_mb=30.0,
                estimated_ram_mb=250.0,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["mediapipe"],
            ),
        ]

    def refresh_status(self) -> None:
        for spec in self._specs:
            missing_pkgs = [p for p in spec.required_packages if importlib.util.find_spec(p) is None]
            if missing_pkgs:
                spec.status = "BLOCKED"
                spec.status_reason = f"Missing runtime package(s): {', '.join(missing_pkgs)} (requires user approval to install)."
                continue
            if spec.weights_path:
                wfile = self.models_root / spec.weights_path
                if not wfile.is_file():
                    spec.status = "BLOCKED"
                    spec.status_reason = f"Model weights not downloaded ({wfile}); requires explicit approval."
                    continue
            spec.status = "VERIFIED"
            spec.status_reason = "Runtime and required assets available locally."

    def list_models(self, task: str | None = None) -> list[VisualModelSpec]:
        if task is None:
            return list(self._specs)
        return [s for s in self._specs if s.task == task]

    def get_model(self, model_id: str) -> VisualModelSpec | None:
        for s in self._specs:
            if s.model_id == model_id:
                return s
        return None
