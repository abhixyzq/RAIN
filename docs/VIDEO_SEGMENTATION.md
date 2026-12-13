# Video Segmentation (`rain.visual.segmentation`)

Provides classical `segment_grabcut` (bbox/point-guided) and `segment_chromakey` (HSV keying), both explicitly labeled `is_ai_model=False`.

AI semantic/video segmentation (`sam2_1_hiera_tiny`) is `BLOCKED` awaiting `onnxruntime` and model weight approval and is never confused with classical GrabCut.
