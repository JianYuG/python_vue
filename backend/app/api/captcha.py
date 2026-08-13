"""
图片验证码接口
- 使用 Pillow 绘制验证码图片，返回 base64
- 服务端内存缓存验证码（带过期时间）
"""
import base64
import random
import string
import time
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from fastapi import APIRouter

from app.core.result import Result

router = APIRouter(prefix="/api/captcha", tags=["验证码"])

# ─── 验证码缓存 ─────────────────────────────────────────────────────────────
_captcha_store: dict = {}
_CAPTCHA_EXPIRE_SECONDS = 300  # 5 分钟
_MAX_STORE_SIZE = 2000

# ─── 预加载字体（只执行一次，避免每次请求搜索字体） ──────────────────────────
_FONT_SIZE = 30
_font = None

def _load_font():
    """启动时预加载字体"""
    global _font
    # 优先用 captcha 库自带字体
    try:
        import captcha
        ttf_path = Path(captcha.__file__).parent / "data" / "DroidSansMono.ttf"
        if ttf_path.exists():
            _font = ImageFont.truetype(str(ttf_path), _FONT_SIZE)
            return
    except Exception:
        pass
    # Windows 常见字体
    for name in ["arial.ttf", "consola.ttf", "C:/Windows/Fonts/arial.ttf"]:
        try:
            _font = ImageFont.truetype(name, _FONT_SIZE)
            return
        except (IOError, OSError):
            continue
    # 兜底：默认位图字体
    _font = ImageFont.load_default()

_load_font()


def _cleanup_expired():
    now = time.time()
    expired = [k for k, (_, exp) in _captcha_store.items() if now > exp]
    for k in expired:
        _captcha_store.pop(k, None)


def verify_captcha(captcha_id: str, captcha_code: str) -> bool:
    """校验验证码（忽略大小写），用后即删。"""
    if not captcha_id or not captcha_code:
        return False
    item = _captcha_store.pop(captcha_id, None)
    if not item:
        return False
    code, expire_time = item
    if time.time() > expire_time:
        return False
    return code.lower() == captcha_code.strip().lower()


# ─── 颜色池 ─────────────────────────────────────────────────────────────────
_COLORS = [
    (220, 38, 38), (37, 99, 235), (22, 163, 74),
    (217, 119, 6), (147, 51, 234), (14, 165, 233),
    (244, 63, 94), (15, 118, 110),
]


def _generate_image(code: str) -> str:
    """快速生成验证码图片，返回 base64 字符串"""
    width, height = 140, 44
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # 绘制字符（随机颜色 + 随机 Y 偏移）
    char_w = (width - 16) // len(code)
    for i, ch in enumerate(code):
        color = random.choice(_COLORS)
        x = 8 + i * char_w + random.randint(-2, 2)
        y = random.randint(2, 10)
        draw.text((x, y), ch, font=_font, fill=color)

    # 干扰线 3~4 条
    for _ in range(random.randint(3, 4)):
        x1, y1 = random.randint(0, width), random.randint(0, height)
        x2, y2 = random.randint(0, width), random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=random.choice(_COLORS), width=1)

    # 噪点
    for _ in range(40):
        x, y = random.randint(0, width - 1), random.randint(0, height - 1)
        draw.point((x, y), fill=random.choice(_COLORS))

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


@router.get("/image", summary="获取图片验证码")
async def get_captcha_image():
    """生成验证码图片，返回 { captcha_id, image }"""
    if len(_captcha_store) > _MAX_STORE_SIZE:
        _cleanup_expired()

    # 生成 5 位字符（去除易混淆）
    chars = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    code = "".join(random.choices(chars, k=5))

    # 直接同步生成（极轻量，<5ms）
    try:
        img_base64 = _generate_image(code)
    except Exception as e:
        return Result.error(code=500, message=f"验证码生成失败: {str(e)}")

    captcha_id = uuid.uuid4().hex
    _captcha_store[captcha_id] = (code, time.time() + _CAPTCHA_EXPIRE_SECONDS)

    return Result.ok(data={
        "captcha_id": captcha_id,
        "image": f"data:image/png;base64,{img_base64}"
    })
