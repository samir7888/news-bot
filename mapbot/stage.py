"""Hybrid stage: map scenes, globe scenes, charts/timelines and puppet 'story' scenes."""
import numpy as np
import skia
from .maps import MapRenderer, W, H, reset_text
from .anim.engine import Stage as PuppetStage
from .visuals import ChartScene, TimelineScene, FlagCompareScene


class Stage:
    def __init__(self, characters, scenes):
        self.scenes = scenes
        self.map = MapRenderer()
        self.surface = skia.Surface(W, H)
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
        c.restore()
        arr = self.surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        return np.ascontiguousarray(arr[:, :, :3])

    def text_boxes(self):
        from .maps import TEXT_BOXES
        return list(TEXT_BOXES)

    def still(self, i, lt, path):
        from PIL import Image
        Image.fromarray(self.frame(i, lt, 6.0)).save(path, "JPEG", quality=92)

