"""약 상자 사진과 출처. 사진은 assets/photos에 있고 출처는 data/photos.json에 적는다."""

from pathlib import Path

from PIL import Image
from pydantic import BaseModel, ConfigDict

FOLDER = Path(__file__).resolve().parents[2] / "assets" / "photos"


class Photo(BaseModel):
    """상자 사진 한 장. 자유 이용 사진만 쓰므로 출처와 라이선스가 꼭 있어야 한다.

    퍼블릭 도메인은 라이선스 주소가 없어 `license_url`을 비운다.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_id: str
    file: str
    note_ko: str
    author: str
    source_ko: str
    source_url: str
    license: str
    license_url: str
    changes_ko: str

    @property
    def size(self) -> tuple[int, int]:
        """사진의 너비와 높이. 화면이 사진을 받기 전에 자리를 비워 두는 데 쓴다."""
        with Image.open(FOLDER / self.file) as image:
            return image.size


class _PhotoFile(BaseModel):
    photos: tuple[Photo, ...]


def load_photos(path: Path) -> tuple[Photo, ...]:
    """사진 목록을 읽는다."""
    return _PhotoFile.model_validate_json(path.read_bytes()).photos
