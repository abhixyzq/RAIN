# Object Detection (`rain.visual.detector`)

`detect_objects_in_frame` and `detect_objects_in_video` perform deterministic OpenCV salience, motion-delta, and optional HSV color-hint detection with IoU NMS and `VisualAnalysisProvenance(is_ai_model=False)`.

Open-vocabulary semantic class detection (`rtdetr_l_onnx`, `grounding_dino_tiny`) remains `BLOCKED` until `onnxruntime` and model weights are approved.
