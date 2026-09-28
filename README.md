# jev_into_codex

`jev_into_codex` は、Codex が候補選択、順位付け、分類、採点、根拠確認を行う直前に JEV を使うための暗黙起動スキルです。Codex は候補・基準・実行を担い、JEV は型付きの小さな意味判断を返します。自由文を生成する LLM の代替ではありません。

## 導入すると判断時に自動で動く範囲

スキルのメタデータで `allow_implicit_invocation: true` を指定しています。Codex はユーザーの依頼がスキル説明に一致すると判断した場合、利用者が `$jev-into-codex` を明示しなくてもこのスキルを読み込みます。次の処理では、スキルが有効なら JEV を先に呼びます。

- 与えられた候補からの選択
- 検索結果、取得文書、既知の作業候補の順位付け
- 定義済みの水準による優先度、緊急度、品質、リスクの評価
- 記録や証拠が条件を満たすかの確認

Codex のスキルは、メタデータを読んだモデルが適合性を判断して読み込む仕組みです。スキル単体は全ユーザー発話を強制的に横取りしません。本リポジトリは Codex が提供する暗黙起動の範囲で、判断を伴う依頼を自動検出します。全ターンでの強制実行が必要なシステムでは、別途エージェント実行基盤のフックまたは MCP ツールとして実装してください。

## インストール

```powershell
npx skills add yoshinsk/jev_into_codex --skill jev-into-codex -g
```

導入後は Codex の新しいターンから認識されます。実際に JEV API を呼ぶ環境では、TypeSafe の API キーを `TYPESAFE_API_KEY` として実行環境へ安全に注入してください。キーをリポジトリ、`.env`、コマンド引数、ログ、会話へ書かないでください。

スキル本体は Python 3.10 以上だけで動きます。HTTP クライアントや TypeSafe SDK の追加導入は不要です。`uv` は文書 lint など、このリポジトリの開発・検証に使えます。

## Windows での API Key 設定

API Key を書くファイルはありません。Windows のユーザー環境変数に保存します。`.env`、リポジトリ内の設定ファイル、PowerShell のコマンド引数へ API Key を書かないでください。

1. Windows の「環境変数」を開く。
2. 「ユーザー環境変数」で「新規」を選ぶ。
3. 変数名を `TYPESAFE_API_KEY`、変数値を TypeSafe の API Key にする。
4. Codex を完全に終了して再起動する。

Codex は起動時の環境変数を子プロセスへ引き継ぎます。再起動後、次のコマンドで API Key を表示せずに接続を確認できます。`status` が `ok` なら認証、API 呼び出し、型付き応答の検証まで成功しています。

```powershell
$jevSkill = Join-Path $env:USERPROFILE ".codex\skills\jev-into-codex"
@'
{
  "state": "JEV connectivity check: the service is ready.",
  "questions": {
    "ready": {
      "type": "noul",
      "instructions": "Does the state explicitly state that the service is ready?"
    }
  }
}
'@ | python (Join-Path $jevSkill "scripts\jev_decide.py")
```

## JEV の呼び出しは fail-open で止める

同梱する `scripts/jev_decide.py` は TypeSafe の `POST /v1/systemone` を呼び、`choice`、`score`、`noul` の入力と応答を検証します。Choice と Score では、候補・確率分布・確信度の整合を確認します。Score では水準との対応表、確率加重値、利用量も検証します。

API キー未設定、通信障害、レート制限後の再試行失敗、応答不整合、機密情報らしき入力では、スクリプトは判断結果を作りません。`unavailable`、`invalid_response`、`blocked_sensitive` を返し、Codex は決定的ロジック、追加調査、生成 LLM、または人の確認へ戻ります。

JEV を使わない仕事も明示しています。数値計算、日時比較、自由文・コード生成、候補を持たない戦略立案、多段推論、不可逆な外部操作の許可判断は JEV に渡しません。JEV の確信度は内容の正しさや権限を保証しないためです。

## 配布する構成

```text
skills/jev-into-codex/
├── SKILL.md                    # 暗黙起動の条件と判断手順
├── agents/openai.yaml          # Codex 用の暗黙起動メタデータ
├── scripts/jev_decide.py       # API・機密情報・応答契約の安全ゲート
└── tests/test_jev_decide.py    # ネットワーク不要の契約テスト
```

## API を使わない検証

`--dry-run` は API を呼ばず、リクエスト形状と機密情報ゲートを確認します。

```powershell
@'
{
  "state": {"request": "ログイン障害が発生している"},
  "questions": {
    "route": {
      "type": "choice",
      "instructions": "どの担当が対応するべきか",
      "criteria": {
        "platform": "可用性または認証の障害",
        "support": "一般的な問い合わせ",
        "other": "どちらにも当てはまらない"
      }
    }
  }
}
'@ | python skills/jev-into-codex/scripts/jev_decide.py --dry-run

python -m unittest discover -s skills/jev-into-codex/tests -v
```

## 参照資料

- [OpenAI: Skills](https://developers.openai.com/api/docs/guides/tools-skills) — Codex はスキルの名称と説明から適合するスキルを選択します。
- [OpenAI: Plugins の Skills](https://developers.openai.com/plugins/concepts/skills) — `SKILL.md` と暗黙起動を含むスキルの役割。
- [TypeSafe: API reference](https://docs.typesafe.ai/api) — `state`、`model`、`questions`、型付き応答の HTTP 契約。
- [TypeSafe: Jev とコーディングエージェント](https://docs.typesafe.ai/introduction/coding-agents) — JEV はコーディングエージェントの LLM を置き換えず、アプリケーション内の構造化判断に使います。

## ライセンス

このリポジトリは [MIT License](LICENSE) で公開します。TypeSafe API と JEV には提供元の利用条件が適用されます。
