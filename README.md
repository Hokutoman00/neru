# ネル (Neru) — Neuro-sama 型 AI VTuber v0

Claude のweightをVTuber harnessに挿し込んだらこうなる、の最小実装。
Vedalの Neuro-sama 構成 (prompter / llmWrapper / tts / stt + Live2D) のうち、
**prompter + llm + tts のループ部分** を再現する。Live2DはV1以降。

## 構造

```
[8秒tick loop (neuro_loop.py)]
  │
  ├─→ perception.py
  │     ├─ screenshot (mss)
  │     ├─ phash 比較で「変化あり」検出
  │     └─ chat.jsonl の未読 tail
  │
  ├─→ decide_action()  ← prompter相当
  │     優先順: chat > screen-change > idle
  │     gap < 6s なら silent
  │
  ├─→ brain.py (ollama HTTP)
  │     ├─ describe_screen: qwen2.5vl:7b
  │     └─ speak_as_persona: llama3.2:3b + persona.md
  │
  └─→ speak.py
        ├─ subtitle.txt 更新 (OBS overlay source 用)
        ├─ speech.jsonl 履歴
        └─ ../voice/speak.mjs (msedge-tts ja-JP-NanamiNeural)
```

## 起動

```powershell
# 1. Ollama Desktop を起動 (port 11434)
# 2. 起動
powershell -ExecutionPolicy Bypass -File .claude\neuro\start.ps1
```

初回は venv 作成 + mss/pillow/requests install。Whisper のような数GB DLは無し。

## 喋らせる / 入力する

```powershell
# 視聴者発言を queue に append (誰でも追加可)
python .claude\neuro\perception.py chat "今何やってんの?"

# 単発で TTS テスト
python .claude\neuro\speak.py "テストです"

# vision モデル単発
python .claude\neuro\brain.py vision
```

## カスタマイズ

| 触る場所 | 何が変わる |
|---|---|
| `persona.md` | 性格・口調 |
| `neuro_loop.py` の定数 | tick速度・沈黙閾値・screen commentaryの頻度 |
| `brain.py` `BRAIN_MODEL` | llama3.2:3b → 別モデル (`gemma2:2b`等) |
| `speak.mjs` `VOICE` | TTS声質 (`ja-JP-AoiNeural`/`ja-JP-MayuNeural`等) |

## OBS overlay 連携 (任意)

OBS の Text source で「Read from file」を有効化 → `state/subtitle.txt` を指定。
ネルが喋るたびに subtitle が更新される。

## 既知の制約 (v0)

- **Live2D avatar 無し** — 声と字幕だけ。表情・口パクは v1
- **Twitch chat 未統合** — chat.jsonl 経由のみ。Twitch IRC bot 追加は v1
- **game-specific 統合無し** — screen-view だけ。osu!/Minecraft 連携は v2+
- **fine-tune 無し** — persona は prompt のみ。本家Neuroは weight 更新あり
- **連続発話の被り** — `blocking=False` で TTS 投げっぱなしのため、tick が近すぎると音が重なる。MIN_GAP_SEC で抑止しているが完全ではない
- **コスト** — llama3.2:3b はローカル、無料。Claude 切替時は API 課金注意

## 拡張ロードマップ

- v0.1: 連続発話キュー (TTS 終了待ち)
- v0.2: Discord channel を chat queue に接続
- v0.3: speech.jsonl からの「自己学習」(Vedalがやってる fine-tune 相当を prompt 圧縮で擬似)
- v1.0: Live2D (VTube Studio + AbletonOSC 既存) + 口パク
- v1.1: Twitch IRC integration
- v2.0: game-specific state ingestion (osu! beatmap, Minecraft API)

## Neuro-sama との対応表

| Neuro-sama | ネル v0 |
|---|---|
| 自家製 2B LLM (q2_k) | ollama llama3.2:3b (Q4_K_M, 汎用) |
| Azure Ashley TTS +25% pitch | msedge-tts NanamiNeural (pitch等倍) |
| Live2D + C# rig | (未実装) |
| prompter.py | `neuro_loop.py decide_action()` |
| llmWrapper.py | `brain.py` |
| stt.py | `../voice/voice-loop.py` (既存、流用可) |
| tts.py | `../voice/speak.mjs` (既存、流用) |
| Vedal手動fine-tune | persona.md (prompt-only) |
| Twitch chat | `state/chat.jsonl` (file-based stub) |
