# Visual Model Registry (`rain.visual.detector_registry`)

`VisualModelRegistry` probes installed runtimes (`cv2`, `numpy`, `onnxruntime`, `openvino`, `mediapipe`, `pytesseract`, `rapidocr_onnxruntime`) and local weights in `models/visual/` before reporting availability.

- **VERIFIED (Classical CV):** `opencv_salience_motion_detector`, `opencv_iou_appearance_mot`, `opencv_lk_optical_flow`, `opencv_grabcut_chromakey`, `opencv_telea_inpaint`.
- **BLOCKED (Awaiting User Approval):** `rtdetr_l_onnx` (Apache-2.0, ~135 MB), `grounding_dino_tiny` (Apache-2.0, ~680 MB), `sam2_1_hiera_tiny` (Apache-2.0, ~155 MB), `depth_anything_v2_small_onnx` (Apache-2.0, ~99 MB), `rvm_mobilenetv3_onnx` (GPL-3.0, non-commercial flag), `paddleocr_v4` (Apache-2.0, ~45 MB), `mediapipe_pose_face` (Apache-2.0, ~30 MB).
