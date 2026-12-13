# MLT Framework Integration (`rain.bridge.mlt_kdenlive`)

`export_mlt_kdenlive_xml(timeline, output_path)` generates valid MLT XML in pure Python (`xml.etree.ElementTree`) with `<profile>`, `<producer>`, `<playlist>`, and `<tractor>` nodes.

- **Status:** `PARTIAL` — XML generation and structural validation are `VERIFIED`; live playback/rendering via the `melt` CLI is `UNVERIFIED` because `melt` is not installed on the current Windows host.
