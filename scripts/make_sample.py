from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main() -> None:
    destination = Path("sample-input.png")
    image = Image.new("RGB", (480, 300), "#ecebe6")
    draw = ImageDraw.Draw(image)
    draw.rectangle((28, 28, 452, 272), outline="#222222", width=3)
    for x in range(60, 430, 40):
        draw.line((x, 50, 480 - x // 2, 250), fill="#8a8a86", width=1)
    draw.ellipse((92, 78, 226, 212), fill="#bd3247")
    draw.rounded_rectangle((250, 80, 402, 210), radius=22, fill="#242424")
    draw.text((76, 235), "UPSCALE LAB · TEXT 012345", fill="#1b1b1b", font=ImageFont.load_default())
    image.save(destination)
    print(destination.resolve())


if __name__ == "__main__":
    main()
