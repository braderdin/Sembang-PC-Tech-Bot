#!/usr/bin/env python3
"""
Shopee Bluesky AI Persona Engine (Sembang PC & Tech Malaysia)
Lokasi Fail: src/shopee_bluesky_Ai_persona.py

Hierarki Pelaksanaan:
1. Keutamaan Utama: Local LLM (Qwen3.5-4B-GGUF) - 5x Percubaan.
2. Fallback OpenRouter:
   - Primary Model: 3x cubaan (sela 2s)
   - Fallback Model 1: 2x cubaan (sela 2s)
   - Fallback Model 2: 2x cubaan (sela 2s)
   - Fallback Model 3: 2x cubaan (sela 2s)
3. Fallback Statik Bersih (Had Ketat Maksimum <= 295 aksara).
"""

import os
import re
import sys
import time
import requests
import importlib.util
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Callable
from dotenv import load_dotenv

# 1. Konfigurasi Laluan Projek & Environment
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

env_local = PROJECT_ROOT / ".env.local"
if env_local.exists():
    load_dotenv(dotenv_path=env_local)
else:
    load_dotenv()

# Senarai kata sauh Bahasa Melayu untuk pengesahan kualiti Bluesky
MALAY_ANCHOR_WORDS = {
    "yang", "dan", "di", "ke", "kat", "ni", "tu", "dah", "nak", "ada",
    "kita", "korang", "saya", "buat", "bila", "dengan", "pun", "rasa",
    "meja", "setup", "pc", "kerja", "santai", "tengok", "dalam", "untuk",
    "tak", "bukan", "memang", "lagi", "padu", "mantap", "kemas", "berbaloi"
}

SYSTEM_PROMPT = """
Anda ialah Tech Specialist yang menulis ulasan padat gajet/PC di Bluesky untuk "Sembang PC & Tech Malaysia".
Format penulisan ialah MIKRO-BLOG SANGAT PADAT: Terus ke inti pati, fakta perkakasan pantas, dan santai.

GAYA BAHASA & STRUKTUR:
1. BAHASA: 100% Bahasa Melayu santai komuniti tech ("Barang padu ni...", "Korang yang nak kemaskan setup...", "Berbaloi gila harga ni").
2. DILARANG SAMA SEKALI guna bahasa kaku atau perkataan Indonesia ("bisa", "banget", "nggak").
3. STRUKTUR TEKS (HAD KETAT: 100 HINGGA 160 AKSARA SAHAJA UNTUK BADAN TEKS):
   - Nyatakan 1 fungsi/kelebihan utama barang dengan pantas dan ringkas.
4. ARAHAN PANTANGAN KETAT:
   - DILARANG letak sebarang pautan/link atau hashtag di dalam respon AI (pautan dan hashtag akan dipasang automatik oleh skrip).
   - TERUS TULIS AYAT KANDUNGAN tanpa sebarang mukadimah AI.
"""


def _load_local_llm_function() -> Optional[Callable]:
    """Memuatkan fungsi query_local_qwen35 secara dinamik daripada src/locallm_Qwen3.5-4B-GGUF.py."""
    try:
        module_path = PROJECT_ROOT / "src" / "locallm_Qwen3.5-4B-GGUF.py"
        if not module_path.exists():
            return None

        spec = importlib.util.spec_from_file_location("local_qwen_engine", str(module_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return getattr(mod, "query_local_qwen35", None)
    except Exception as e:
        print(f"⚠️ [BLUESKY AI] Modul tempatan Qwen3.5 tidak dapat dimuatkan: {e}")
    return None


def clean_bluesky_text(text: str) -> str:
    """Membersihkan teks daripada token LLM, reasoning tag, simbol rosak, dan mukadimah bot."""
    if not text:
        return ""

    # 1. Buang tag pemikiran reasoning model AI
    text = re.sub(r'<think>[\s\S]*?</think>', '', text, flags=re.IGNORECASE)

    # 2. Buang token khas LLM
    text = re.sub(r'<pad>|<unk>|<s>|</s>|\[PAD\]|\[UNK\]|<\|.*?\|>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'[ðâ][\x80-\xbf]{1,4}', '', text)
    text = re.sub(r'[\x80-\x9f]', '', text)

    # 3. Buang mukadimah pembantu AI
    text = re.sub(r'(?i)^\s*(?:yo|hai|salam|hello)?[^\n]*?(?:cadangan|kapsyen|caption|post)[^\n]*?\n+', '', text)
    text = re.sub(r'(?i)\*\*caption\s*(?:bluesky)?\s*:\*\*', '', text)
    text = re.sub(r'(?i)\n+\s*\*{0,2}tips\s*tambahan[^\n]*\*{0,2}[\s\S]*$', '', text)
    text = re.sub(r'\*\*\*', '', text)

    # 4. Kemaskan ruang kosong
    lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.splitlines()]
    return " ".join([line for line in lines if line]).strip()


def smart_trim_bluesky(text: str, max_chars: int = 160) -> str:
    """Memotong teks ulasan secara pintar pada tanda baca atau ruang kosong."""
    if not text or len(text) <= max_chars:
        return text

    trimmed = text[:max_chars]
    last_punc = max(trimmed.rfind('.'), trimmed.rfind('!'), trimmed.rfind('?'))

    if last_punc != -1 and last_punc > 50:
        return trimmed[:last_punc + 1].strip()

    last_space = trimmed.rfind(' ')
    if last_space != -1:
        return trimmed[:last_space].strip() + "..."

    return trimmed[:max_chars - 3] + "..."


def is_valid_bluesky_caption(text: str, min_len: int = 30) -> bool:
    """Menyemak kualiti teks, mengelakkan token gelung dan memastikan ketepatan Bahasa Melayu."""
    if not text or len(text.strip()) < min_len:
        return False
    if "<pad>" in text.lower() or "<unk>" in text.lower():
        return False

    if re.search(r'(\b\w+\b)(?:\s+\1){2,}', text, flags=re.IGNORECASE):
        return False

    words = [w.lower() for w in re.findall(r'\b[a-zA-Z]+\b', text)]
    if len(words) < 6:
        return False

    unique_words = set(words)
    if len(unique_words) / len(words) < 0.40:
        return False

    matching_anchors = unique_words.intersection(MALAY_ANCHOR_WORDS)
    if len(matching_anchors) < 2:
        return False

    return True


class ShopeeBlueskyAIPersona:
    """Enjin AI Persona Bluesky dengan Keutamaan Local LLM & Multi-tier OpenRouter Fallback."""

    def __init__(self):
        self.base_url = (os.getenv("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1").strip().rstrip("/")
        self.api_key = os.getenv("OPENROUTER_API_KEY", "").strip()

        # Susunan Model OpenRouter Mengikut Keutamaan
        self.model_primary = (
            os.getenv("OPENROUTER_MODEL_PRIMARY", "").strip()
            or os.getenv("SHOPEE_OPENROUTER_MODEL", "").strip()
            or os.getenv("OPENROUTER_MODEL", "").strip()
        )
        self.model_fallback_1 = (
            os.getenv("OPENROUTER_MODEL_FALLBACK_1", "").strip()
            or os.getenv("SHOPEE_OPENROUTER_MODEL_FALLBACK", "").strip()
            or os.getenv("OPENROUTER_MODEL_FALLBACK", "").strip()
        )
        self.model_fallback_2 = os.getenv("OPENROUTER_MODEL_FALLBACK_2", "").strip()
        self.model_fallback_3 = os.getenv("OPENROUTER_MODEL_FALLBACK_3", "").strip()

        # Pemuat Local LLM
        self.local_query_fn = _load_local_llm_function()

    def _call_local_llm(self, system_prompt: str, user_prompt: str, max_body_allowed: int) -> Tuple[bool, Optional[str]]:
        """Mencuba janaan teks melalui Local LLM Qwen3.5-4B GGUF sehingga 5x percubaan."""
        if self.local_query_fn is None:
            self.local_query_fn = _load_local_llm_function()

        if self.local_query_fn is None:
            return False, None

        for attempt in range(1, 6):
            print(f"🏠 [BLUESKY AI LOCAL] Mencuba Local LLM Qwen3.5 (Percubaan {attempt}/5)...")
            try:
                ok, raw_text, meta = self.local_query_fn(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    max_tokens=200,
                    temperature=0.7,
                    enable_thinking=False
                )
                if ok and raw_text:
                    cleaned_body = clean_bluesky_text(raw_text)
                    final_body = smart_trim_bluesky(cleaned_body, max_chars=max_body_allowed)
                    if is_valid_bluesky_caption(final_body, min_len=25):
                        print(f"✅ [BLUESKY AI LOCAL SUCCESS] Janaan Tempatan Berjaya ({meta.get('elapsed_seconds', 0)}s).")
                        return True, final_body
                    else:
                        print(f"⚠️ [BLUESKY AI LOCAL WARN] Percubaan {attempt} gagal tapisan kualiti Bluesky.")
                else:
                    print(f"⚠️ [BLUESKY AI LOCAL WARN] Ralat inferens tempatan: {raw_text}")
            except Exception as e:
                print(f"❌ [BLUESKY AI LOCAL EXCEPTION] Percubaan {attempt}: {e}")

            time.sleep(1)

        return False, None

    def _call_openrouter_api(self, model_name: str, system_prompt: str, user_prompt: str, max_retries: int = 2) -> Tuple[bool, Optional[str]]:
        """Memanggil endpoint OpenRouter API dengan kawalan sela masa dan percubaan semula."""
        if not self.base_url or not self.api_key or not model_name:
            return False, None

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "HTTP-Referer": "https://sembangpctech.local",
            "X-Title": "Sembang PC & Tech Bluesky Bot",
        }

        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt.strip()},
                {"role": "user", "content": user_prompt.strip()},
            ],
            "temperature": 0.65,
            "max_tokens": 200,
        }

        url = f"{self.base_url}/chat/completions"

        for attempt in range(1, max_retries + 1):
            try:
                res = requests.post(url, json=payload, headers=headers, timeout=20)
                res.encoding = "utf-8"

                if res.status_code in [429, 502, 503]:
                    print(f"  ⚠️ [BLUESKY AI HTTP {res.status_code}] Model '{model_name}' sesak. Menunggu 2 saat (Percubaan {attempt}/{max_retries})...")
                    time.sleep(2)
                    continue

                if res.status_code == 200:
                    data = res.json()
                    if "choices" in data and len(data["choices"]) > 0:
                        content = data["choices"][0]["message"]["content"].strip()
                        return True, content
                else:
                    print(f"  ⚠️ [BLUESKY AI HTTP {res.status_code}]: {res.text[:100]}")
                    time.sleep(2)

            except Exception as e:
                print(f"  ⚠️ [BLUESKY AI EXCEPTION]: {e}")
                time.sleep(2)

        return False, None

    def generate_caption(self, product_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Menjana kapsyen penuh Bluesky Feed bersama pautan Shopee (Maksimum TEGAS <= 295 aksara).
        Memulangkan: (success_bool, full_bluesky_text)
        """
        raw_title = str(product_data.get("shopee_product_name") or product_data.get("title") or "Gajet Pilihan").strip()
        clean_title = re.sub(r'\s+', ' ', raw_title)[:55].strip()
        brand = product_data.get("shopee_brand") or product_data.get("brand") or "Shopee Preferred"
        price = product_data.get("shopee_price") or product_data.get("price") or ""
        aff_link = str(product_data.get("shopee_affiliate_link") or product_data.get("affiliate_link") or "").strip()

        price_str = f"RM {float(price):.2f}" if price and str(price).replace('.', '', 1).isdigit() else ""

        # Bina komponen pautan & hashtag di penghujung teks
        link_part = f"\n\n🛒 Shopee: {aff_link}" if aff_link else ""
        hashtag_part = "\n\n#SembangPCTech #ShopeeMY"
        footer = f"{link_part}{hashtag_part}"

        # Had maksimum ketat keseluruhan Bluesky ialah 300 aksara. Kita sasarkan 290 aksara untuk zon selamat.
        max_body_allowed = 290 - len(footer)
        if max_body_allowed > 160:
            max_body_allowed = 160
        elif max_body_allowed < 60:
            max_body_allowed = 90

        fallback_body = (
            f"Korang yang tengah nak kemaskan ruang meja atau cari gajet praktikal, tengok {clean_title} ni! "
            f"Kualiti solid dan sangat berbaloi."
        )

        user_prompt = f"""
Sila hasilkan 1 ulasan pantas Bluesky (100 - 150 aksara sahaja) untuk produk ini:
- Nama Produk: {clean_title}
- Jenama: {brand}
- Harga: {price_str if price_str else 'Harga Berbaloi'}

Peringatan: JANGAN letak link atau hashtag. Tulis ayat ulasan padat sahaja.
"""

        # =====================================================================
        # TIER 1: CUBA LOCAL LLM (5X RETRY)
        # =====================================================================
        local_ok, local_body = self._call_local_llm(SYSTEM_PROMPT, user_prompt, max_body_allowed=max_body_allowed)
        if local_ok and local_body:
            full_post = f"{local_body}{footer}".strip()
            if len(full_post) > 295:
                excess = len(full_post) - 295
                trimmed_body = smart_trim_bluesky(local_body, max_chars=len(local_body) - excess - 5)
                full_post = f"{trimmed_body}{footer}".strip()
            return True, full_post

        print("🌐 [BLUESKY AI NOTICE] Local LLM tidak tersedia atau gagal. Mengaktifkan saluran OpenRouter...")

        # =====================================================================
        # TIER 2: FALLBACK OPENROUTER PIPELINE
        # =====================================================================
        openrouter_pipeline = [
            (self.model_primary, 3, "Primary"),
            (self.model_fallback_1, 2, "Fallback 1"),
            (self.model_fallback_2, 2, "Fallback 2"),
            (self.model_fallback_3, 2, "Fallback 3"),
        ]

        active_models = [(m, retries, label) for m, retries, label in openrouter_pipeline if m]

        for model_name, retries, label in active_models:
            print(f"🤖 [BLUESKY AI OPENROUTER] Mencuba Model [{label}]: '{model_name}' ({retries}x cubaan, sela 2s)...")
            ok_call, raw_content = self._call_openrouter_api(model_name, SYSTEM_PROMPT, user_prompt, max_retries=retries)

            if ok_call and raw_content:
                cleaned_body = clean_bluesky_text(raw_content)
                final_body = smart_trim_bluesky(cleaned_body, max_chars=max_body_allowed)

                if is_valid_bluesky_caption(final_body, min_len=25):
                    full_post = f"{final_body}{footer}".strip()
                    if len(full_post) > 295:
                        excess = len(full_post) - 295
                        final_body = smart_trim_bluesky(final_body, max_chars=len(final_body) - excess - 5)
                        full_post = f"{final_body}{footer}".strip()

                    print(f"✅ [BLUESKY AI SUCCESS] Kapsyen Bluesky berjaya dijana ({len(full_post)}/295 aksara | Model: '{model_name}').")
                    return True, full_post
                else:
                    print(f"⚠️ [BLUESKY AI GLITCH] Teks gagal tapisan kualiti untuk model '{model_name}'.")

        # =====================================================================
        # TIER 3: STATIK FALLBACK KESELAMATAN
        # =====================================================================
        print("🛡️ [BLUESKY AI FALLBACK] Mengaktifkan kapsyen Bluesky sandaran bersih.")
        trimmed_fallback_body = smart_trim_bluesky(fallback_body, max_chars=max_body_allowed)
        full_fallback = f"{trimmed_fallback_body}{footer}".strip()
        return True, full_fallback[:295]


# Singleton instance untuk kegunaan modular
shopee_bluesky_ai = ShopeeBlueskyAIPersona()