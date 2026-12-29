# EV Battery Defect Inspection — Synthetic YOLO Dataset

**Prince Kumar · B.Tech Electrical Engineering · Sandip University, Nashik**

An original procedural Blender battery-module inspection prototype generating synthetic labeled images for potential YOLO-compatible defect research. No detector has been trained; no experimental cell, thermal, electrical, structural, battery safety or commercial deployment claim.

![Actual native Blender CPU Cycles battery render](media/actual_native_hero.png)

## Engineering model

Four 4 × 6 arrays (96 total 21700 cylindrical cells, 21 × 70 mm), 28 mm cell pitch, copper row busbars, 32 hex fasteners, holders, aluminum cooling fins, studio 3-point lighting and an illustrative cyan optical scan grid. Materials and all geometry are procedural; no externally sourced models, textures, HDRI or weights.

A randomized camera projects the defective model's bounding corners using Blender camera-space coordinates. Normalized box center and dimensions convert to YOLO top-left convention. Surface-ray visibility samples and bounds/overlap admission reject ambiguous cases. Missing fasteners are represented by the expected seat footprint; not a claim of visible absent geometry.

| Verification item | Observed result |
|---|---|
| Actual native PNGs | **5** × 640×640, Cycles CPU, 32 samples |
| Matching YOLO labels | 5 label files; 26 boxes |
| Class 0 thermal defect | 15 boxes |
| Class 1 loose/missing bolt | 11 boxes: 5 lifted/tilted, 6 missing expected seats |
| Geometry-only randomized checks | 50 cases, 269 accepted boxes |
| Independent native reopen | 11/11 checks passed |

![Actual rendered sample with independently checked annotation overlay](media/qa/battery_000000_QA.png)

## Dataset

`dataset/images/` contains unmodified actual rendered PNGs. `dataset/labels/` contains matching YOLO TXT files. `dataset/dataset_manifest.json` records the seed, variant, device and annotation metadata; `dataset/class_names.json` maps labels. QA overlays are separate under `media/qa/`: these are not training images.

## Reproduce

Blender 4.0+ targeted, actual verification on Blender 4.3.2. Open the original generation script in Blender Scripting or use an independent new output folder:

```sh
blender -b -t 2 --python-exit-code 1 --python source/EV_Battery_YOLOv8.py -- --num-images 5 --output-dir ./sample_run --save-scene ./sample_run/EV_Battery_Module.blend
```

For geometry-only validation use `--num-images 50 --validate-only`. The script sets up an isolated scene, restores healthy materials/bolt states, and refuses overwriting files. Source verification helper scripts were used with the exact original package; inspect argument/hardcoded path settings before using them on a fresh output folder. RTX 3050 and OptiX hardware path were not verified in this run; cloud fallback was CPU with denoising disabled because no compatible denoiser was exposed. Start with five and monitor resources before increasing batches.

## Documentation

- [EV_Battery_Defect_Inspection.pptx](docs/EV_Battery_Defect_Inspection.pptx)
- [EV_Battery_Defect_Inspection_Report.docx](docs/EV_Battery_Defect_Inspection_Report.docx)
- [EV_Battery_Defect_Inspection_Report.pdf](docs/EV_Battery_Defect_Inspection_Report.pdf)

- [Native reopen log public excerpt](verification/final_reopen.log)
- [Image and annotation audit](verification/output_verification.json)
- [Geometry-only summary](verification/geometry_50_final_summary.json)

## Limitations and distribution

No 1,000-image generation, physical battery defect, YOLO training, model accuracy, GPU performance or safety validation is asserted. The native binary scene is held privately because it retains internal workspace references; the exact standalone source generator regenerates the reference scene without redistribution of that binary. The original unmodified images and annotation labels are supplied. No protected third-party media, software binaries, credentials or source paths included. No new open-source license is asserted in this proposal.


## Additional native dataset evidence

The four other actual synthetic Cycles samples have independently checked YOLO annotation overlays. These are generated images, not actual battery photographs or detector predictions; training images stay separate and unmodified in `dataset/images/`.

| Sample 1 | Sample 2 |
|---|---|
| ![Native rendered sample 1 and annotation QA](media/qa/battery_000001_QA.png) | ![Native rendered sample 2 and annotation QA](media/qa/battery_000002_QA.png) |
| Sample 3 | Sample 4 |
| ![Native rendered sample 3 and annotation QA](media/qa/battery_000003_QA.png) | ![Native rendered sample 4 and annotation QA](media/qa/battery_000004_QA.png) |

**Exact source:** [procedural Blender generator](source/EV_Battery_YOLOv8.py) · [dataset verification](source/verify_dataset.py) · [native reopen verification](source/verify_native.py). Original source, images and previously published numerical results are unchanged. No detector training, GPU timing or physical battery validation is claimed.
