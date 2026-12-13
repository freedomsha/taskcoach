"""Conserver la description wx d'origine et les options propres à Tk."""
import json
import re

_KEYS = ("family", "size", "weight", "slant", "underline", "overstrike")


def _options(font):
    values = {key: font.cget(key) for key in _KEYS}
    for key in ("size", "underline", "overstrike"):
        values[key] = int(values[key])
    return values


def encode_font(font):
    native = getattr(font, "GetNativeFontInfoDesc", None)
    if callable(native):
        return {"font": str(native())}
    opts = _options(font)
    saved = getattr(font, "_taskcoach_xml", None)
    if saved and saved[0] == opts:
        return saved[1].copy()
    # Description lisible par wxGTK, avec détails Tk pour un retour exact.
    parts = [opts["family"]]
    if opts["weight"] == "bold":
        parts.append("Bold")
    if opts["slant"] == "italic":
        parts.append("Italic")
    parts.append(str(abs(opts["size"]) or 10))
    return {"font": " ".join(parts), "tkFont": json.dumps(opts, ensure_ascii=False)}


def decode_tk_font(text, extra, default_size):
    from tkinter.font import Font

    attrs = {"font": text}
    if extra:
        data = json.loads(extra)
        opts = {key: data[key] for key in _KEYS}
        attrs["tkFont"] = extra
    else:
        # Descriptions wxGTK « DejaVu Sans Bold 11 » ou « Arial 10 bold ».
        words = text.split()
        opts = dict(size=default_size)
        while words:
            word = words[-1].lower()
            if word in ("bold", "italic", "oblique", "normal", "regular"):
                if word == "bold":
                    opts["weight"] = "bold"
                elif word in ("italic", "oblique"):
                    opts["slant"] = "italic"
            elif re.fullmatch(r"-?\d+(?:\.\d+)?", word):
                size = round(float(word))
                if size < 0 or size >= 4:
                    opts["size"] = size
            else:
                break
            words.pop()
        opts["family"] = " ".join(words) or "Sans"
    font = Font(**opts)
    font._taskcoach_xml = (_options(font), attrs)
    return font
