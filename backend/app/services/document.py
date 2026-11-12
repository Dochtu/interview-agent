"""文档文本抽取。

MinerU 走 Open API 的两段式上传：申请上传链接 -> PUT 文件 -> 轮询任务 -> 下载 zip 取 markdown。
pypdf 为降级实现，只抽纯文本，不认版式、公式、表格。
"""

import io
import time
import zipfile
from pathlib import Path
from typing import Protocol

import httpx

from app.config import get_settings


class DocumentExtractor(Protocol):
    def extract(self, file_path: Path) -> str:
        ...


class PyPDFExtractor:
    """降级实现：无外部依赖的纯文本抽取。"""

    def extract(self, file_path: Path) -> str:
        max_chars = get_settings().document.max_chars
        suffix = file_path.suffix.lower()

        if suffix == ".docx":
            from docx import Document

            doc = Document(str(file_path))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        elif suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            text = file_path.read_text(encoding="utf-8", errors="ignore")

        return text.strip()[:max_chars]


class MinerUExtractor:
    """MinerU Open API 实现。"""

    def extract(self, file_path: Path) -> str:
        cfg = get_settings().document
        token = cfg.mineru_token.get_secret_value()
        if not token:
            raise RuntimeError("DOCUMENT__MINERU_TOKEN 未配置")

        headers = {"Authorization": f"Bearer {token}"}

        with httpx.Client(timeout=60) as client:
            resp = client.post(
                f"{cfg.mineru_base}/file-urls/batch",
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "enable_formula": True,
                    "language": cfg.language,
                    "files": [{"name": file_path.name, "is_ocr": False}],
                },
            )
            payload = resp.json()
            if payload.get("code") != 0:
                raise RuntimeError(f"申请上传链接失败：{payload.get('msg')}")

            batch_id = payload["data"]["batch_id"]
            upload_url = payload["data"]["file_urls"][0]

            # PUT 到 OSS 预签名地址，不能携带 Authorization，否则签名校验失败
            put = client.put(upload_url, content=file_path.read_bytes())
            put.raise_for_status()

            deadline = time.time() + cfg.timeout
            result: dict = {}
            while time.time() < deadline:
                time.sleep(cfg.poll_interval)
                query = client.get(
                    f"{cfg.mineru_base}/extract-results/batch/{batch_id}",
                    headers=headers,
                ).json()
                items = (query.get("data") or {}).get("extract_result") or []
                if not items:
                    continue

                result = items[0]
                state = result.get("state")
                if state == "failed":
                    raise RuntimeError(f"MinerU 解析失败：{result.get('err_msg')}")
                if state == "done":
                    break
            else:
                raise TimeoutError(f"解析超时（{cfg.timeout}s），batch_id={batch_id}")

            zip_resp = client.get(result["full_zip_url"])
            zip_resp.raise_for_status()

        archive = zipfile.ZipFile(io.BytesIO(zip_resp.content))
        markdowns = [n for n in archive.namelist() if n.endswith(".md")]
        if not markdowns:
            raise RuntimeError("MinerU 返回包中没有 markdown")

        return archive.read(markdowns[0]).decode("utf-8", errors="ignore")[
            : cfg.max_chars
        ]


def get_extractor() -> DocumentExtractor:
    if get_settings().document.provider == "mineru":
        return MinerUExtractor()
    return PyPDFExtractor()
