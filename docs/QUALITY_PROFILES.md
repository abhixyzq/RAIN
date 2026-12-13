# Quality Profiles (`quality_profiles.py`)

**Version:** RAIN v0.12.0

## Built-in Profiles

| Profile | Target LUFS | Max True Peak (dBTP) | Min Width | Min Height | Aspect Tolerance |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `product_ad` | `-14.0` | `-1.0` | `1280` | `720` | `0.02` |
| `cinematic_montage` | `-16.0` | `-1.0` | `1920` | `1080` | `0.02` |
| `social_reel` | `-14.0` | `-1.0` | `1080` | `1920` | `0.02` |

Each profile is represented as a typed `QualityProfile` Pydantic model and can be selected per `QualityInspectionRequest(profile_name=...)`.
