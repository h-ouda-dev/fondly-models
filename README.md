# Fondly models

On-device AI model files for **Fondly**, the private photo search app for Android.

Installs from Google Play get these models as Play asset packs. Builds installed any other way
(Android Studio, a shared APK) download them from the
[`models-v2` release](../../releases/tag/models-v2) here, and check each file against the SHA-256 in
`models.json` before using it. Nothing about the user or their photos is sent: these are plain file
downloads, and all the AI runs on the phone.

| Files | Model | Licence |
|---|---|---|
| `pecore_b16_*`, `pecore_s16_*` | Meta Perception Encoder PE-Core B/16 and S/16 (scene search) | Apache-2.0 |
| `face_detection_yunet_2023mar.onnx` | OpenCV Zoo YuNet (face detection) | MIT |
| `face_recognition_sface_2021dec.onnx` | OpenCV Zoo SFace (face recognition) | Apache-2.0 |
| `ppocrv6_*` | PaddleOCR PP-OCRv6 (text in photos) | Apache-2.0 |
| `clip_vitb32_*` | OpenCLIP ViT-B/32 DataComp-XL (comparison, debug builds only) | MIT |
| `siglip2_*` | Google SigLIP 2 base (comparison, debug builds only) | Apache-2.0 |

The files are converted to ONNX and compressed for phones; see `MODEL_LICENSES.txt` and
`selection.json` in the release. This repository holds only the model files, not the app.
