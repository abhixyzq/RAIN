# Mask Engine & Propagation (`rain.visual.mask_propagation`)

`propagate_mask_optical_flow` warps an initial segmentation mask across subsequent frames using dense Farneback optical flow, automatically halting at hard scene boundaries (`scene_cut_threshold=45.0`) to prevent propagating masks across unrelated scenes.
