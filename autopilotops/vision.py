"""Local screenshot matching and OCR for controlled synthetic screens."""
import re
import subprocess
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Match:
    x: int
    y: int
    width: int
    height: int
    confidence: float


def locate_template(screen: np.ndarray, template: np.ndarray) -> Match:
    if screen.ndim != 2 or template.ndim != 2 or screen.dtype != np.uint8 or template.dtype != np.uint8:
        raise ValueError("Expected 8-bit grayscale images")
    height, width = template.shape
    if not (12 <= height <= screen.shape[0] <= 1600 and 12 <= width <= screen.shape[1] <= 2400):
        raise ValueError("Image dimensions outside the supported bounds")
    if float(template.std()) < 3:
        raise ValueError("Template lacks identifying features")
    scores = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(scores)
    # Suppress overlapping positions before checking for a competing match.
    scores[max(0, y-height+1):y+height, max(0, x-width+1):x+width] = -1
    competing = float(scores.max())
    if score < 0.93 or score - competing < 0.10:
        raise ValueError("Visual match is weak or ambiguous")
    return Match(x, y, width, height, float(score))


def recognize_label(screen: np.ndarray, match: Match) -> str:
    crop = screen[match.y:match.y+match.height, match.x:match.x+match.width]
    if crop.shape != (match.height, match.width) or not 12 <= match.height <= 200 or not 12 <= match.width <= 800:
        raise ValueError("OCR region outside permitted bounds")
    enlarged = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    normalized = cv2.threshold(enlarged, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    ok, image = cv2.imencode(".png", normalized)
    if not ok:
        raise ValueError("Could not encode OCR region")
    result = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "7", "tsv"],
                            input=image.tobytes(), capture_output=True, check=True, timeout=8)
    words = []
    for row in result.stdout.decode("utf-8").splitlines()[1:]:
        columns = row.split("\t", 11)
        if len(columns) == 12 and columns[11].strip():
            if float(columns[10]) < 70:
                raise ValueError("OCR did not reach the minimum confidence")
            words.append(columns[11])
    text = re.sub(r"\s+", " ", " ".join(words)).strip()
    if not text:
        raise ValueError("No label found")
    return text


def locate_verified_label(screen: np.ndarray, template: np.ndarray, expected_label: str) -> Match:
    """Require agreement from both the visual template and the recognized label."""
    expected = re.sub(r"\s+", " ", expected_label).strip().casefold()
    if not expected or len(expected) > 100:
        raise ValueError("Invalid expected label")
    match = locate_template(screen, template)
    if recognize_label(screen, match).casefold() != expected:
        raise ValueError("OCR label did not match the approved control")
    return match
