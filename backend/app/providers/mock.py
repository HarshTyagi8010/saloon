import io
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


class MockProvider:
    name = "mock"

    def __init__(self, name: str = "mock", custom_bytes: bytes | None = None, fail: bool = False):
        self.name = name
        self.custom_bytes = custom_bytes
        self.fail = fail

    async def generate(self, prompt: str, reference_images: list[bytes], size: str = "1024x1024") -> bytes:
        if self.fail:
            raise RuntimeError("Simulated provider quota or rate-limit error")
        if self.custom_bytes:
            return self.custom_bytes

        # If a reference image is provided, transform it realistically for the try-on preview
        if reference_images:
            try:
                base_img = Image.open(io.BytesIO(reference_images[0])).convert("RGB")
            except Exception:
                base_img = Image.new("RGB", (768, 1024), color=(245, 239, 230))
        else:
            base_img = Image.new("RGB", (768, 1024), color=(245, 239, 230))

        # Enhance or adjust tone subtly
        enhancer = ImageEnhance.Color(base_img)
        styled_img = enhancer.enhance(1.15)
        contrast = ImageEnhance.Contrast(styled_img)
        styled_img = contrast.enhance(1.05)

        # Draw clean beauty studio label bar on top
        draw = ImageDraw.Draw(styled_img)
        w, h = styled_img.size
        bar_height = 48
        draw.rectangle([0, h - bar_height, w, h], fill=(42, 31, 26, 220))
        draw.text((20, h - bar_height + 14), "GLOW · TRY-ON PREVIEW", fill=(200, 155, 90))

        out = io.BytesIO()
        styled_img.save(out, format="JPEG", quality=92)
        return out.getvalue()
