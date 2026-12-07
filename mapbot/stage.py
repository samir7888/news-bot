"""Hybrid stage: map scenes, globe scenes and puppet 'story' scenes."""
import numpy as np
import skia
from .maps import MapRenderer, W, H
from .anim.engine import Stage as PuppetStage


class Stage:
    def __init__(self, characters, scenes):
        self.scenes = scenes
        self.map = MapRenderer()
        self.surface = skia.Surface(W, H)
        story = [s for s in scenes if s["kind"] == "story"]
        self.pup = PuppetStage(characters, story) if story else None
        self.pidx, n = {}, 0
        for i, s in enumerate(scenes):
            if s["kind"] == "story":
                self.pidx[i] = n; n += 1
            else:
                self.map.prepare(s)

    def frame(self, i, lt, D):
        sc = self.scenes[i]
        if sc["kind"] == "story":
            return self.pup.frame(self.pidx[i], lt, D)
        c = self.surface.getCanvas()
        c.save()
        if sc["kind"] == "globe":
            self.map.draw_globe(c, sc, lt, D)
        else:
            self.map.draw(c, sc, lt, D)
        c.restore()
        arr = self.surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        return np.ascontiguousarray(arr[:, :, :3])

    def still(self, i, lt, path):
        from PIL import Image
        Image.fromarray(self.frame(i, lt, 6.0)).save(path, "JPEG", quality=92)
