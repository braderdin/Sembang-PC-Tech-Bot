#!/usr/bin/env python3
"""
Shopee Facebook AI Persona Engine (Sembang PC & Tech Malaysia)
Lokasi Fail: src/shopee_fb_Ai_persona.py

Hierarki Pelaksanaan:
1. Keutamaan Utama: Local LLM (Qwen3.5-4B-GGUF) - 5x Percubaan.
2. Fallback OpenRouter:
   - Primary Model: 3x cubaan (sela 2s)
   - Fallback Model 1: 2x cubaan (sela 2s)
   - Fallback Model 2: 2x cubaan (sela 2s)
   - Fallback Model 3: 2x cubaan (sela 2s)
3. Fallback Statik Bersih (Zero Failure Guarantee).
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

# Senarai kata sauh Bahasa Melayu untuk pengesahan kualiti teks (Guardrail)
MALAY_ANCHOR_WORDS = {
    "yang", "dan", "di", "ke", "kat", "ni", "tu", "dah", "nak", "ada",
    "kita", "korang", "saya", "buat", "bila", "dengan", "pun", "rasa",
    "meja", "setup", "pc", "kerja", "santai", "tengok", "dalam", "untuk",
    "tak", "bukan", "memang", "lagi", "padu", "mantap", "kemas", "berbaloi"
}

SYSTEM_PROMPT = """
Anda ialah Penulis & Tech Specialist rasmi untuk Facebook Page "Sembang PC & Tech Malaysia".
Gaya penulisan anda mestilah SANTAI, BERCERITA (Storytelling), INFORMATIF, dan MESRA komuniti tech/gaming Malaysia.

GAYA BAHASA & STRUKTUR KAPSYEN:
1. BAHASA: 100% Bahasa Melayu santai komuniti tech tempatan ("Korang yang tengah nak upgrade setup...", "Barang ni memang padu...", "Kabel tak berserabut dah", "Sangat berbaloi").
2. DILARANG SAMA SEKALI guna bahasa kaku atau Bahasa Indonesia ("bisa", "banget", "nggak", "komputer jinjing").
3. STRUKTUR TEKS (ZON EMAS: 500 HINGGA 700 AKSARA):
   - Fasa 1 (Hook & Masalah Setup): Mulakan dengan situasi berkaitan masalah setup meja, keperluan upgrade perkakasan PC, atau gajet harian.
   - Fasa 2 (Ulasan & Kelebihan): Huraikan kelebihan produk dan senaraikan 2 hingga 3 poin utama menggunakan simbol bullet point (•).
   - Fasa 3 (Call To Action Ruangan Komen - WAJIB):
     "👉 Pautan belian rasmi Shopee abang dah sediakan di ruangan komen pertama di bawah ya! 👇"
   - Fasa 4 (Hashtags Rasmi):
     #SembangPCTech #TechMalaysia #PCSetup #RacunGajet #ShopeeMY

ARAHAN PANTANGAN KETAT:
- DILARANG meletakkan pautan (URL/Link) di dalam teks ini (kerana link diletakkan di ruangan komen).
- TERUS TULIS AYAT KANDUNGAN TANPA sebarang mukadimah AI seperti "Berikut adalah kapsyen...".
- Panjang teks WAJIB di antara 500 hingga 700 aksara.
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
        print(f"⚠️ [FB AI] Modul tempatan Qwen3.5 tidak dapat dimuatkan: {e}")
    return None


def clean_glitches_and_meta(text: str) -> str:
    """Membersihkan teks daripada token LLM, reasoning tag, simbol asing, dan mukadimah bot."""
    if not text:
        return ""

    # 1. Buang tag pemikiran reasoning model AI
    text = re.sub(r'<think>[\s\S]*?</think>', '', text, flags=re.IGNORECASE)

    # 2. Buang token khas LLM
    text = re.sub(r'<pad>|<unk>|<s>|</s>|\[PAD\]|\[UNK\]|<\|.*?\|>', '', text, flags=re.IGNORECASE)

    # 3. Standardkan bullet points
    for sym in ["❖", "◆", "◇", "►", "▪", "▲", "★", "➡", "➢", "*"]:
        text = text.replace(sym, "•")

    # 4. Buang teks pembuka / penutup AI
    text = re.sub(r'(?i)^\s*(?:yo|hai|salam|hello)?[^\n]*?(?:cadangan|kapsyen|caption)[^\n]*?\n+', '', text)
    text = re.sub(r'(?i)\*\*caption\s*(?:facebook)?\s*:\*\*', '', text)
    text = re.sub(r'\*\*\*', '', text)

    # 5. Tapis aksara bukan Rumi jika berlaku glitch model
    text = re.sub(r'[^\x00-\x7F\u00C0-\u024F\s.,!?:;\'"()/\-#@+•]', '', text)

    # 6. Susun baris perenggan
    lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.splitlines()]
    return "\n".join([line for line in lines if line]).strip()


def smart_trim_fb_text(text: str, max_chars: int = 700) -> str:
    """Memotong teks secara kemas pada noktah atau tanda baca terakhir sekiranya melebihi had 700 aksara."""
    if not text or len(text) <= max_chars:
        return text

    trimmed = text[:max_chars]
    last_punc = max(trimmed.rfind('.'), trimmed.rfind('!'), trimmed.rfind('?'), trimmed.rfind('\n'))

    if last_punc != -1 and last_punc > 400:
        return trimmed[:last_punc + 1].strip()

    last_space = trimmed.rfind(' ')
    if last_space != -1:
        return trimmed[:last_space].strip() + "..."
    return trimmed + "..."


def is_valid_fb_caption(text: str) -> bool:
    """Menyemak kualiti teks, kepelbagaian perkataan, dan ketepatan Bahasa Melayu."""
    if not text or len(text.strip()) < 250:
        return False
    if "<pad>" in text.lower() or "<unk>" in text.lower():
        return False

    # Semak jika terdapat pengulangan perkataan berturut-turut
    if re.search(r'(\b\w+\b)(?:\s+\1){2,}', text, flags=re.IGNORECASE):
        return False

    words = [w.lower() for w in re.findall(r'\b[a-zA-Z]+\b', text)]
    if len(words) < 30:
        return False

    unique_words = set(words)
    if len(unique_words) / len(words) < 0.45:
        return False

    matching_anchors = unique_words.intersection(MALAY_ANCHOR_WORDS)
    if len(matching_anchors) < 3:
        return False

    return True


class ShopeeFBAIPersona:
    """Enjin AI Persona Facebook dengan Keutamaan Local LLM & Multi-tier OpenRouter Fallback."""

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

    def _call_local_llm(self, system_prompt: str, user_prompt: str) -> Tuple[bool, Optional[str]]:
        """Mencuba janaan teks melalui Local LLM Qwen3.5-4B GGUF sehingga 5x percubaan."""
        if self.local_query_fn is None:
            self.local_query_fn = _load_local_llm_function()

        if self.local_query_fn is None:
            return False, None

        for attempt in range(1, 6):
            print(f"🏠 [FB AI LOCAL] Mencuba Local LLM Qwen3.5 (Percubaan {attempt}/5)...")
            try:
                ok, raw_text, meta = self.local_query_fn(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    max_tokens=600,
                    temperature=0.7,
                    enable_thinking=False
                )
                if ok and raw_text:
                    cleaned = clean_glitches_and_meta(raw_text)
                    final_caption = smart_trim_fb_text(cleaned, max_chars=700)
                    if is_valid_fb_caption(final_caption):
                        print(f"✅ [FB AI LOCAL SUCCESS] Janaan Tempatan Berjaya ({meta.get('elapsed_seconds', 0)}s | {len(final_caption)} aksara).")
                        return True, final_caption
                    else:
                        print(f"⚠️ [FB AI LOCAL WARN] Percubaan {attempt} gagal melepasi tapisan kualiti teks.")
                else:
                    print(f"⚠️ [FB AI LOCAL WARN] Ralat inferens tempatan: {raw_text}")
            except Exception as e:
                print(f"❌ [FB AI LOCAL EXCEPTION] Percubaan {attempt}: {e}")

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
            "X-Title": "Sembang PC & Tech FB Bot",
        }

        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt.strip()},
                {"role": "user", "content": user_prompt.strip()},
            ],
            "temperature": 0.68,
            "max_tokens": 600,
        }

        url = f"{self.base_url}/chat/completions"

        for attempt in range(1, max_retries + 1):
            try:
                res = requests.post(url, json=payload, headers=headers, timeout=25)
                res.encoding = "utf-8"

                if res.status_code in [429, 502, 503]:
                    print(f"  ⚠️ [FB AI HTTP {res.status_code}] Model '{model_name}' sesak. Menunggu 2 saat (Percubaan {attempt}/{max_retries})...")
                    time.sleep(2)
                    continue

                if res.status_code == 200:
                    data = res.json()
                    if "choices" in data and len(data["choices"]) > 0:
                        content = data["choices"][0]["message"]["content"].strip()
                        return True, content
                else:
                    print(f"  ⚠️ [FB AI HTTP {res.status_code}]: {res.text[:100]}")
                    time.sleep(2)

            except Exception as e:
                print(f"  ⚠️ [FB AI EXCEPTION]: {e}")
                time.sleep(2)

        return False, None

    def generate_caption(self, product_data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Menjana kapsyen Facebook Feed (500 - 700 Aksara):
        1. Keutamaan: Local LLM (5x).
        2. Fallback: OpenRouter Primary (3x) -> Fallback 1 (2x) -> Fallback 2 (2x) -> Fallback 3 (2x).
        3. Fallback Statik Bersih jika semua gagal.
        """
        raw_title = str(product_data.get("shopee_product_name") or product_data.get("title") or "Gajet Pilihan").strip()
        clean_title = re.sub(r'\s+', ' ', raw_title)[:75].strip()
        brand = product_data.get("shopee_brand") or product_data.get("brand") or "Pilihan Komuniti"
        price = product_data.get("shopee_price") or product_data.get("price") or ""
        category = product_data.get("shopee_category") or product_data.get("category") or "Aksesori PC & Gajet"

        price_str = f"RM {float(price):.2f}" if price and str(price).replace('.', '', 1).isdigit() else "Tawaran Berbaloi"

        fallback_caption = (
            f"Korang yang tengah nak kemaskan setup meja atau upgrade barang PC, wajib tengok {clean_title} ni! "
            f"Bila ruang kerja teratur, baru lah selesa nak layan game atau buat kerja lama-lama.\n\n"
            f"Antara kelebihan utama yang padu:\n"
            f"• Kualiti binaan kemas & tahan lasak ({brand})\n"
            f"• Prestasi mantap dan padan dengan harga {price_str}\n"
            f"• Menjadikan ruang meja nampak lebih moden & tersusun\n\n"
            f"👉 Pautan belian rasmi Shopee abang dah sediakan di ruangan komen pertama di bawah ya! 👇\n\n"
            f"#SembangPCTech #TechMalaysia #PCSetup #RacunGajet #ShopeeMY"
        )

        user_prompt = f"""
Sila hasilkan 1 kapsyen Facebook ulasan santai gaya Sembang PC & Tech Malaysia (500 - 700 aksara) untuk produk ini:
- Nama Produk: {clean_title}
- Jenama / Kualiti: {brand}
- Kategori: {category}
- Anggaran Harga: {price_str}

Peringatan: JANGAN letak sebarang link. Pastikan ayat CTA ruangan komen disertakan di akhir ayat.
"""

        # =====================================================================
        # TIER 1: CUBA LOCAL LLM (5X RETRY)
        # =====================================================================
        local_ok, local_caption = self._call_local_llm(SYSTEM_PROMPT, user_prompt)
        if local_ok and local_caption:
            if "komen pertama" not in local_caption.lower():
                local_caption += "\n\n👉 Pautan belian rasmi Shopee abang dah sediakan di ruangan komen pertama di bawah ya! 👇"
            return True, local_caption

        print("🌐 [FB AI NOTICE] Local LLM tidak tersedia atau gagal. Mengaktifkan saluran OpenRouter...")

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
            print(f"🤖 [FB AI OPENROUTER] Mencuba Model [{label}]: '{model_name}' ({retries}x cubaan, sela 2s)...")
            ok_call, raw_content = self._call_openrouter_api(model_name, SYSTEM_PROMPT, user_prompt, max_retries=retries)

            if ok_call and raw_content:
                cleaned = clean_glitches_and_meta(raw_content)
                final_caption = smart_trim_fb_text(cleaned, max_chars=700)

                if is_valid_fb_caption(final_caption):
                    if "komen pertama" not in final_caption.lower():
                        final_caption += "\n\n👉 Pautan belian rasmi Shopee abang dah sediakan di ruangan komen pertama di bawah ya! 👇"

                    print(f"✅ [FB AI SUCCESS] Kapsyen Facebook berjaya dijana ({len(final_caption)} aksara | Model: '{model_name}').")
                    return True, final_caption
                else:
                    print(f"⚠️ [FB AI GLITCH] Teks tidak menepati kualiti untuk model '{model_name}'.")

        # =====================================================================
        # TIER 3: STATIK FALLBACK KESELAMATAN
        # =====================================================================
        print("🛡️ [FB AI FALLBACK] Mengaktifkan kapsyen Facebook sandaran bersih.")
        return True, fallback_caption


# Singleton instance untuk kegunaan modular
shopee_fb_ai = ShopeeFBAIPersona()