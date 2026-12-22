# jev_into_codex

`jev_into_codex` は、Codex が候補を選んだり、記録をもとに条件を満たすか確かめたりするときに JEV を呼び出すスキルです。Codex が候補と判断基準を示し、JEV が選択結果や確率を返します。結果に応じて次の処理を実行するのは Codex です。文章の生成には引き続き LLM を使います。

## JEV を自動で使う場面

Codex は依頼がスキルの説明に合うと判断すると、利用者が `$jev-into-codex` と指定しなくてもスキルを読み込みます。自動起動の設定は `allow_implicit_invocation: true` です。スキルを読み込んだ Codex は、次の判断が作業の進め方や結果の提示順に影響するときに JEV を先に呼びます。

- 与えられた候補からの選択
- 検索結果、取得文書、既知の作業候補の順位付け
- 定義済みの水準による優先度、緊急度、品質、リスクの評価
- 記録や証拠が条件を満たすかの確認

どのスキルを使うかは Codex が名前と説明をもとに判断するため、この設定だけで毎回 JEV が起動するとは限りません。毎回の実行が必要な場合は、エージェントの実行環境にフックを設けるか、依頼のたびに MCP ツールを呼び出す処理を組み込んでください。

## インストール

```powershell
npx skills add yoshinsk/jev_into_codex --skill jev-into-codex -g
```

インストール後は次の依頼から Codex がスキルを認識します。TypeSafe の API キーは環境変数 `TYPESAFE_API_KEY` に設定してください。キーをリポジトリ、`.env`、コマンド引数、ログ、会話に書かないでください。

スキル本体は Python 3.10 以上だけで動きます。HTTP クライアントや TypeSafe SDK の追加導入は不要です。`uv` は文書 lint など、このリポジトリの開発・検証に使えます。

## Windows での API キーの設定

Windows のユーザー環境変数に API キーを保存します。設定ファイルの編集や `jev setup-key` の実行は不要です。

1. Windows の「環境変数」を開く。
2. 「ユーザー環境変数」で「新規」を選ぶ。
3. 「変数名」に `TYPESAFE_API_KEY`、「変数値」に TypeSafe の API キーを入力して保存する。
4. Codex を完全に終了して再起動する。

再起動すると、Codex から起動した Python にも環境変数が引き継がれます。新しく開いた PowerShell で次のコマンドを実行すると、キーを表示せずに接続を確認できます。`status` が `ok` なら、認証から API の応答の検証まで成功です。

スクリプトは `model` を省略すると安定版を指す `jev-latest` を使います。参照先は更新されるため、実際に応答したバージョンは結果の `model` で確認してください。特定のバージョンを使う場合は、[公開モデル一覧](https://docs.typesafe.ai/models) のモデル ID を `state` と同じ階層の `model` に指定します。

```powershell
$jevSkill = Join-Path $env:USERPROFILE ".codex\skills\jev-into-codex"
if (-not (Test-Path (Join-Path $jevSkill "scripts\jev_decide.py"))) {
    $jevSkill = Join-Path $env:USERPROFILE ".agents\skills\jev-into-codex"
}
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

## 応答の検証と判断できない場合の処理

`scripts/jev_decide.py` は `choice`、`score`、`noul` の入力を検証してから TypeSafe の `POST /v1/systemone` を呼び出します。応答では質問ごとの回答の型とリクエスト全体のトークン使用量を確認します。

Choice と Score では確率分布と確信度の範囲を確認します。さらに、Choice では選んだ候補の確率が最大か、Score では評価の各段階に説明があり、点数が確率による加重平均と一致するかを確かめます。

API キーが未設定の場合や、通信に失敗した場合、レート制限で再試行しても応答を得られなかった場合は `unavailable` を返します。応答が仕様に合わなければ `invalid_response`、入力に機密情報の可能性がある文字列を検出した場合は送信前に `blocked_sensitive` を返します。

いずれの場合も Codex は JEV の結果を使わず、既存のルール、追加調査、LLM の推論、人による確認のいずれかで判断します。

数値計算、日時の比較、文章やコードの生成、候補が決まっていない戦略立案、複数段階の推論には JEV を使いません。確信度が高くても結果の正しさや操作の権限は保証されないため、取り消せない外部操作の許可も JEV に判断させません。

## 配布する構成

```text
skills/jev-into-codex/
├── SKILL.md                    # 暗黙起動の条件と判断手順
├── agents/openai.yaml          # Codex 用の暗黙起動メタデータ
├── scripts/jev_decide.py       # 入力の確認、API の呼び出し、応答の検証
└── tests/test_jev_decide.py    # ネットワーク不要の契約テスト
```

## API を使わない検証

リポジトリの直下で次のコマンドを実行してください。`--dry-run` を付けると、API に送信せずに入力の形式やサイズを確認し、機密情報の可能性がある文字列を検出します。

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
