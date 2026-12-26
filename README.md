# 세관 검색대

일본에서 약을 사거나 짐을 싸기 전에, 한국 세관에 걸리는 성분이 들었는지 찾아보는 휴대폰용 웹이다. 두고 와야 할 약과 세관에 먼저 물어볼 약을 나누고, 걸린 성분과 법령을 함께 보여 준다.

**사이트:** https://48harry.github.io/genrank-customs/

**약을 담아 둔 가방:** https://48harry.github.io/genrank-customs/#bag=eve-quick-dx.pabron-gold-a.loxonin-s (이브퀵 두통약 DX, 파브론 골드 A, 록소닌 S)

**시연 영상:** https://48harry.github.io/genrank-customs/demo.mp4 (88초, 합성 음성. [대본과 사진 출처](docs/video-script.md))

| 첫 화면 | 내 가방 | 세관에 보여 줄 한 장 |
| --- | --- | --- |
| <img src="docs/screens/home.png" width="260" alt="일본어로 두통약을 묻자 AI 6곳 중 4곳이 이브를 권했고 이브는 한국에 못 들고 온다는 첫 화면"> | <img src="docs/screens/bag.png" width="260" alt="담은 약을 두고 올 약과 세관에 물어볼 약으로 나눈 화면"> | <img src="docs/screens/customs.png" width="260" alt="성분 이름과 함량, 법령을 적어 세관에 보여 주는 화면"> |

## 누가 언제 쓰나

일본에 여행 간 사람이 약국 계산대 앞에서 쓴다. 상자에 적힌 이름을 치면 두고 올 약인지, 세관에 물어볼 약인지 나온다. 이미 산 약은 가방에 담아 한꺼번에 본다.

## 무엇을 이었나

AI의 답, 일본의 성분표, 한국의 법령을 약 이름으로 이었다. 많이 권하는 약의 순위가 아니라, 권한 약 가운데 한국에 못 들고 오는 약을 보여 준다.

| 자료 | 가져온 곳 |
| --- | --- |
| 일본어로 물었을 때 AI 6곳이 말한 약 | GenRank API |
| 약에 든 성분과 함량 | 제조사 제품 설명, 일본 의약품 기구(PMDA) 설명서 |
| 한국에서 마약류로 관리하는 성분 | 마약류 관리법 시행령 별표 |

2026년 11월 29일 측정에서 일본어로 두통약을 묻자 AI 6곳 중 4곳이 이브 계열을 말했다. 이브 계열에는 한국에서 향정신성의약품인 알릴이소프로필아세틸우레아가 들어 있다. 이때 두통약으로 나온 약 13개 중 6개는 두고 와야 하고, 감기약으로 나온 약 13개 중 10개는 세관에 먼저 물어봐야 한다. 이 사이트의 표에 있는 약만 센 수다.

## 할 수 있는 일

- 약을 한국어나 일본어 이름으로 찾아 가방에 담고 결과를 본다. "로키소닌"이나 "이브에이"처럼 흔히 적는 다른 표기나 "감기약" 같은 종류로도 찾는다.
- 표에 없는 약은 상자의 성분표를 붙여 넣어 걸리는 성분을 찾는다.
- 가방을 주소로 공유한다. 담은 약은 주소의 `#` 뒤에만 있어 서버로 가지 않는다.
- 질문 6개에 AI마다 어떤 약을 말했는지 본다.

최종 판단은 세관이 한다. 이 표는 법률 자문이 아니고, 먹어도 되는지는 약사에게 묻는다.

## 실행

[uv](https://docs.astral.sh/uv/)가 있으면 API 키 없이 저장된 측정 기록으로 실행할 수 있다.

```sh
uv sync
uv run python -m customs.build
uv run python -m http.server 8123 -d site
```

브라우저에서 `http://localhost:8123`을 연다.

검사는 아래와 같다. JavaScript 테스트에는 Node.js 24가 필요하다.

```sh
uv run ruff check .
uv run mypy
uv run pytest
npm test
```

## GenRank API를 쓰는 곳

자료 출처는 [GenRank.com](https://www.genrank.com/)이고 일본어 지수를 쓴다. 사이트 화면은 긁지 않는다.

| 경로 | 쓰는 곳 |
| --- | --- |
| `GET /api/v2/runs` | 새로 끝난 측정이 있는지 본다 |
| `GET /api/v2/questions/results` | 질문 6개에 AI마다 말한 약을 받는다 |

새 측정을 받으려면 `.env.example`을 `.env`로 복사해 키를 넣고 `uv run python -m customs.refresh`를 실행한다. 새 측정이 없으면 호출 한 번으로 끝난다. 받은 기록은 `data/editions/`에 쌓인다. 문서와 실제 응답이 다른 점은 [docs/api-check.md](docs/api-check.md)에 적었다.

## 판정 방법

판정은 AI가 하지 않는다. [data/rules.json](data/rules.json)의 마약류 성분을 [data/products.json](data/products.json)의 성분표에서 찾는다. 공식 성분표를 못 읽은 약은 "확인이 더 필요해요"로 둔다. AI가 말한 이름이 표의 약과 분명히 맞지 않으면 추측해서 잇지 않는다.

지금 표에는 약 69개가 있다.

| 판정 | 약 |
| --- | --- |
| 두고 오세요 | 6개 |
| 세관에 먼저 물어보세요 | 14개 |
| 걸리는 성분이 없어요 | 45개 |
| 확인이 더 필요해요 | 4개 |

## 배포

[GitHub Actions](.github/workflows/refresh.yml)가 `main`에 올릴 때마다 검사하고 GitHub Pages에 배포한다. 하루 한 번 새 측정을 확인하고, 있을 때만 다시 배포한다.

1. 저장소의 Settings, Pages에서 Source를 GitHub Actions로 고른다.
2. Settings, Secrets and variables, Actions에 `GENRANK_API_KEY`를 넣는다. 없으면 저장된 기록으로 배포한다.

## 만든 방법

코드, 화면, 테스트, 시연 영상, 이 문서는 Claude Code로 만들었다. 영상의 목소리는 Qwen3-TTS로 합성했다. 약의 성분과 법령은 미리 정리한 표를 쓰고, 표에 없는 것은 만들어 넣지 않았다.

화면 글꼴은 Pretendard GOV, 공유 그림의 일본어 글꼴은 IBM Plex Sans JP에서 필요한 글자만 남기고 이름을 바꾼 것이다. 라이선스는 [OFL-Pretendard.txt](assets/fonts/OFL-Pretendard.txt)와 [OFL-Plex.txt](assets/fonts/OFL-Plex.txt)에 있다.

상자 사진은 누구나 쓸 수 있게 공개된 것만 [assets/photos](assets/photos)에 넣고, 찍은 사람과 라이선스를 [data/photos.json](data/photos.json)에 적는다. 두 곳에 더하면 그 약의 페이지에 사진이 나온다. 직접 찍은 사진도 같은 방법으로 넣는다. 사진마다 라이선스가 다르다. 잘라 쓴 CC BY-SA 사진은 고친 사진도 같은 라이선스를 따른다. 사진이 없는 약은 [data/official-pages.json](data/official-pages.json)에 적은 제조사 페이지로 잇는다. 제조사가 링크 조건을 둔 곳은 넣지 않는다.

## 라이선스

코드와 문서, 직접 정리한 표는 [MIT 라이선스](LICENSE)를 따른다. 글꼴, 상자 사진, 사진이 나오는 시연 영상과 화면 그림에는 위에 적은 저마다의 라이선스가 붙는다. [data/editions](data/editions)의 측정 기록은 GenRank.com의 자료라서 MIT에 들지 않는다.
