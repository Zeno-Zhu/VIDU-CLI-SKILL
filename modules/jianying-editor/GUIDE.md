# 剪映草稿与字幕

本模块采用 jianying-editor 的 MIT 授权与 pyJianYingDraft 的 Apache-2.0 授权。保留本目录 LICENSE、scripts/vendor/README.md 和底层库 LICENSE。仅在用户要求剪辑时加载本模块。

## 操作顺序

先核实项目工作目录、画幅、目标草稿名、原片与用户允许使用的音频。只处理用户指定的素材。脚本和输出放在项目内。用 ffprobe 实测素材并按台账核对时长与入出点。按需安装 requirements.txt 中适合当前平台的依赖，不自动安装，不主动联网下载素材。Windows 自动导出有额外依赖，macOS 手动导出。

模块路径是本包 modules/jianying-editor，下面的 module_dir 与 output_dir 分别使用已核对的本包模块路径和项目中新建的草稿目录。不要覆盖已有草稿。

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(module_dir) / "scripts"))
from jy_wrapper import JyProject
project = JyProject("AI_短剧样片", width=1080, height=1920, drafts_root=str(output_dir), overwrite=False)
project.add_media_safe(video_path, start_time="0s", duration="3s")
project.add_text_simple(subtitle, start_time="0s", duration="3s")
project.save()
```

示例只演示首段。实际铺轨对照镜头决策表，字幕按原台词与时间戳制作。字幕底部位置用 ClipSettings，不修改原声。云素材索引在 data/，可用 scripts/asset_search.py 查询。选用音乐、字体、音效前核对授权。优先使用本地素材，调用云资源、语音和网页录制前分别核对来源、费用和授权。未附加独立演示工程、录屏鼠标标记、第三方特效预览包或本机缓存。

## 回读与导出

保存后读取草稿 JSON，核对主轨、字幕、素材路径、时长、素材标识与音轨。必要时使用 scripts/draft_inspector.py 的 summary 或 show 命令核对指定草稿。授权导出后再次核对成片。只交本地草稿时禁止打开剪映或自动发布。完整验收见包根目录 references/50-剪辑与交付.md 与 references/51-素材映射与字幕.md。

## JyProject API

### Constructor

```python
JyProject(project_name: str, width: int = 1920, height: int = 1080, drafts_root: str | None = None, overwrite: bool = True)
```

### Core Lifecycle

- `save()`: persist and patch draft content.
- `get_track_duration(track_name: str) -> int`: timeline end in microseconds.

### Media APIs

- `add_media_safe(media_path, start_time=None, duration=None, track_name=None, source_start=0, **kwargs)`
- `add_audio_safe(media_path, start_time=None, duration=None, track_name="AudioTrack", **kwargs)`
- `add_clip(media_path, source_start, duration, target_start=None, track_name="VideoTrack", **kwargs)`
- `add_cloud_media(query, start_time=None, duration=None, track_name=None)`
- `add_cloud_music(query, start_time=None, duration=None, name=None, duration_s=None)`

### Text / Voice APIs

- `add_text_simple(text, start_time=None, duration="3s", track_name="Subtitles", **kwargs)`
- `add_tts_intelligent(text, speaker="zh_male_huoli", start_time=None, track_name="AudioTrack")`
- `add_narrated_subtitles(text, speaker="zh_female_xiaopengyou", start_time=None, track_name="Subtitles")`

`add_text_simple(..., **kwargs)` supports `style`, `border`, `clip_settings`, `font`, `background`, `shadow`.
Use `clip_settings=draft.ClipSettings(transform_y=-0.8)` for subtitle bottom position.
Do not pass `transform_y` directly as a top-level arg.

### VFX / Transition APIs

- `add_effect_simple(effect_name, start_time=None, duration="3s", track_name="EffectTrack")`
- `add_transition_simple(transition_name, video_segment=None, duration="1s", track_name=None)`
- `add_web_asset_safe(html_path, start_time=None, duration="5s", track_name="WebVfxTrack", output_dir=None)`

