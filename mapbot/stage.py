"""Hybrid stage: map scenes, globe scenes, charts/timelines and puppet 'story' scenes."""
import re

import numpy as np
import requests
import skia
from .maps import MapRenderer, W, H, reset_text
from .anim.engine import Stage as PuppetStage
from .visuals import ChartScene, TimelineScene, FlagCompareScene
from .portraits import draw_person_card, fetch_person_portrait


class Stage:
    def __init__(self, characters, scenes):
        self.scenes = scenes
        self.map = MapRenderer()
        self.surface = skia.Surface(W, H)
        for scene in scenes:
            portrait = scene.get("portrait")
            if scene["kind"] == "story" or not isinstance(portrait, dict):
                continue
            name = str(portrait.get("name", "")).strip()
            narration = str(scene.get("narration", ""))
            if not name or not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", narration, re.I):
                continue
            try:
                asset = fetch_person_portrait(name)
            except (requests.RequestException, OSError, ValueError) as exc:
                safe_name = name.encode("ascii", "backslashreplace").decode("ascii")
                print(f"[portrait] failed to load {safe_name}: {exc}")
                continue
            if asset is None:
                safe_name = name.encode("ascii", "backslashreplace").decode("ascii")
                print(f"[portrait] no freely licensed portrait found for {safe_name}")
                continue
            scene["_portrait_asset"] = asset
        story = [s for s in scenes if s["kind"] == "story"]
        self.pup = PuppetStage(characters, story) if story else None
        self.pidx, n = {}, 0
        self.visuals = {}
        for i, s in enumerate(scenes):
            kind = s["kind"]
            if kind == "story":
                self.pidx[i] = n; n += 1
            elif kind in ("map", "globe", "merge_split", "size_compare"):
                if kind != "map":
                    # Globe / merge / size scenes break camera continuity.
                    self.map._last_exit_cam = None
                self.map.prepare(s)
            elif kind == "chart":
                self.visuals[i] = ChartScene(s)
                self.map._last_exit_cam = None   # chart scenes break map continuity
            elif kind == "timeline":
                self.visuals[i] = TimelineScene(s)
                self.map._last_exit_cam = None
            elif kind == "flag_compare":
                self.visuals[i] = FlagCompareScene(s)
                self.map._last_exit_cam = None

    def frame(self, i, lt, D):
        sc = self.scenes[i]
        if sc["kind"] == "story":
            return self.pup.frame(self.pidx[i], lt, D)
        c = self.surface.getCanvas()
        reset_text()
        c.save()
        kind = sc["kind"]
        if kind == "globe":
            self.map.draw_globe(c, sc, lt, D)
        elif kind in ("chart", "timeline", "flag_compare"):
            self.visuals[i].draw(c, sc, lt, D)
        else:
            self.map.draw(c, sc, lt, D)
        if "_portrait_asset" in sc:
            start = float(sc.get("portrait", {}).get("start", 0.35))
            draw_person_card(c, sc["_portrait_asset"], lt, D, start)
        c.restore()
        arr = self.surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        return np.ascontiguousarray(arr[:, :, :3])

    def text_boxes(self):
        from .maps import TEXT_BOXES
        return list(TEXT_BOXES)

    def still(self, i, lt, path):
        from PIL import Image
        Image.fromarray(self.frame(i, lt, 6.0)).save(path, "JPEG", quality=92)

