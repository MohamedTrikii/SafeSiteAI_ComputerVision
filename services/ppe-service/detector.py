"""PPE detector: the Faster R-CNN trained in kaggle/ppe/train/train_ppe.ipynb.

Three checkpoint formats are accepted: model v1 (PPE, No-PPE), model v2 (helmet, vest, no_helmet, no_vest) and
model v3 (12 classes: helmet, vest, gloves, goggles, boots, mask, each worn or missing). All come out as ``PPE`` /
``No-PPE`` detections (API contract); v2 and v3 also set ``item`` (which equipment the box is about).

The checkpoint ``ppe_fasterrcnn_best.pth`` holds the weights, the class names, the model config (min / max size)
and ``score_threshold``, the operating threshold chosen on val (docs/ppe-model.md), optionally ``score_thresholds``,
one threshold per class. It is loaded once at startup.
torch is imported lazily so that the association rule and the degraded mode work without it.
"""

from __future__ import annotations

import io
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from association import Detection

log = logging.getLogger("ppe-service")

# class name -> (API label, item)
CLASS_SCHEMES = {
    "v1": ["__background__", "PPE", "No-PPE"],
    "v2": ["__background__", "helmet", "vest", "no_helmet", "no_vest"],
    "v3": ["__background__", "helmet", "vest", "no_helmet", "no_vest", "gloves", "no_gloves", "goggles", "no_goggles",
           "boots", "no_boots", "mask", "no_mask"],
}
CLASS_TO_LABEL = {
    "PPE": ("PPE", None), "No-PPE": ("No-PPE", None),
    "helmet": ("PPE", "helmet"), "vest": ("PPE", "vest"),
    "no_helmet": ("No-PPE", "helmet"), "no_vest": ("No-PPE", "vest"),
    **{i: ("PPE", i) for i in ("gloves", "goggles", "boots", "mask")},
    **{f"no_{i}": ("No-PPE", i) for i in ("gloves", "goggles", "boots", "mask")},
}
EXPECTED_CLASSES = CLASS_SCHEMES["v1"]   # kept for callers of the v1 name


def _env_float(name: str) -> float | None:
    v = os.getenv(name, "").strip()
    return float(v) if v else None


def _env_int(name: str) -> int | None:
    v = os.getenv(name, "").strip()
    return int(v) if v else None


def _set_anchors(model, sizes, ratios) -> None:
    """Rebuild the RPN anchors and its two 1x1 output layers as in training (checkpoint config ``anchor_sizes``)."""
    import torch
    from torchvision.models.detection.anchor_utils import AnchorGenerator

    sizes = tuple(tuple(int(x) for x in s) for s in sizes)
    ratios = tuple(float(r) for r in ratios)
    model.rpn.anchor_generator = AnchorGenerator(sizes, (ratios,) * len(sizes))
    n = len(sizes[0]) * len(ratios)
    head = model.rpn.head
    head.cls_logits = torch.nn.Conv2d(head.cls_logits.in_channels, n, 1)
    head.bbox_pred = torch.nn.Conv2d(head.bbox_pred.in_channels, 4 * n, 1)


@dataclass(frozen=True)
class DetectorInfo:
    weights: str
    loaded: bool
    device: str | None = None
    score_threshold: float | None = None
    min_size: int | None = None
    max_size: int | None = None
    epoch: int | None = None
    classes: tuple[str, ...] | None = None
    error: str | None = None


class InvalidImage(ValueError):
    pass


class PPEDetector:
    """Loads the checkpoint; ``loaded`` is False (degraded mode) when the weights are missing or unreadable."""

    def __init__(self, weights: str | os.PathLike):
        self.weights = Path(weights)
        self.model = None
        self.device = None
        self.score_threshold = 0.30
        self.score_thresholds: dict[str, float] = {}   # class name -> threshold, when the checkpoint has them
        self.classes: list[str] = CLASS_SCHEMES["v1"]
        self.info = DetectorInfo(weights=str(self.weights), loaded=False)
        if not self.weights.is_file():
            self.info = DetectorInfo(weights=str(self.weights), loaded=False, error="weights file not found")
            log.warning("DEGRADED MODE: %s not found, every person will be 'to_verify'. "
                        "Download the weights: kaggle kernels output mtrikii/safesiteai-ppe4-training "
                        "-p services/ppe-service/weights", self.weights)
            return
        try:
            self._load()
        except Exception as e:   # a broken file must not stop the service
            self.model = None
            self.info = DetectorInfo(weights=str(self.weights), loaded=False, error=f"{type(e).__name__}: {e}")
            log.exception("DEGRADED MODE: cannot load %s", self.weights)

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def _load(self) -> None:
        import torch
        from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2

        threads = _env_int("PPE_NUM_THREADS")
        if threads:
            torch.set_num_threads(threads)
        want = os.getenv("PPE_DEVICE", "auto").strip().lower()
        self.device = torch.device("cuda" if want in ("auto", "cuda") and torch.cuda.is_available() else "cpu")

        # weights_only: no arbitrary code from the file. The run info stores torch.__version__ (a str subclass).
        from torch.torch_version import TorchVersion
        with torch.serialization.safe_globals([TorchVersion]):
            ckpt = torch.load(self.weights, map_location="cpu", weights_only=True)
        classes = ckpt.get("classes")
        if classes not in CLASS_SCHEMES.values():
            raise ValueError(f"unexpected classes in checkpoint: {classes}")
        self.classes = list(classes)
        cfg = ckpt.get("config", {})
        min_size = _env_int("PPE_MIN_SIZE") or int(cfg.get("min_size", 640))
        max_size = _env_int("PPE_MAX_SIZE") or int(cfg.get("max_size", 1024))
        model = fasterrcnn_resnet50_fpn_v2(weights=None, weights_backbone=None, num_classes=len(classes),
                                           min_size=min_size, max_size=max_size,
                                           box_score_thresh=0.05)   # keep low scores, thresholds are applied later
        if cfg.get("anchor_sizes"):   # model v3: anchors set in training (16 px on P2), see train_ppe.ipynb
            _set_anchors(model, cfg["anchor_sizes"], cfg["anchor_ratios"])
        model.load_state_dict(ckpt["model_state"])
        model.eval().to(self.device)
        self.model = model
        self.score_threshold = float(ckpt.get("score_threshold", 0.30))
        self.score_thresholds = {c: float(t) for c, t in (ckpt.get("score_thresholds") or {}).items()}
        self.info = DetectorInfo(weights=str(self.weights), loaded=True, device=str(self.device),
                                 score_threshold=self.score_threshold, min_size=min_size, max_size=max_size,
                                 epoch=ckpt.get("epoch"), classes=tuple(self.classes[1:]))
        log.info("model loaded: %s (epoch %s, classes %s) on %s, min_size %s, max_size %s, checkpoint threshold %.2f",
                 self.weights, ckpt.get("epoch"), self.classes[1:], self.device, min_size, max_size,
                 self.score_threshold)

    @property
    def has_items(self) -> bool:
        """True for models v2 / v3: detections say which item (helmet, vest, ...) they are about."""
        return self.classes in (CLASS_SCHEMES["v2"], CLASS_SCHEMES["v3"])

    @property
    def items(self) -> tuple[str, ...]:
        """Items the loaded model detects (empty for model v1 or without weights)."""
        if not self.has_items:
            return ()
        return tuple(dict.fromkeys(CLASS_TO_LABEL[c][1] for c in self.classes[1:]))

    def detect(self, image_bytes: bytes, min_score: float = 0.05,
               run_model: bool = True) -> tuple[list[Detection], tuple[int, int]]:
        """Detections with score >= min_score, boxes in original image pixels, and the image (width, height).

        Raises InvalidImage if the bytes are not an image. ``run_model=False`` only checks the image.
        """
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(io.BytesIO(image_bytes)) as im:
                im = im.convert("RGB")
        except (UnidentifiedImageError, OSError) as e:
            raise InvalidImage(f"cannot decode image: {e}") from e
        size = im.size
        if self.model is None or not run_model:
            return [], size

        import torch
        from torchvision.transforms.functional import pil_to_tensor

        x = pil_to_tensor(im).float().div_(255)
        with torch.inference_mode():
            out = self.model([x.to(self.device)])[0]
        dets = []
        for box, label, score in zip(out["boxes"].cpu().tolist(), out["labels"].cpu().tolist(),
                                     out["scores"].cpu().tolist()):
            if score >= min_score and 0 < label < len(self.classes):
                api_label, item = CLASS_TO_LABEL[self.classes[label]]
                dets.append(Detection(label=api_label, box=tuple(round(v, 2) for v in box),
                                      score=round(float(score), 4), item=item))
        return dets, size
