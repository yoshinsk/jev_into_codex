# jev_into_codex

`jev_into_codex` は、Codex が候補を選んだり、記録をもとに条件を満たすか確かめたりするときに JEV を呼び出すスキルです。Codex が候補と判断基準を示し、JEV が選択結果や確率を返します。結果に応じて次の処理を実行するのは Codex です。文章の生成には引き続き LLM を使います。

## JEV を自動で使う場面

Codex は依頼がスキルの説明に合うと判断すると、利用者が `$jev-into-codex` と指定しなくてもスキルを読み込みます。自動起動の設定は `allow_implicit_invocation: true` です。スキルを読み込んだ Codex は、次の判断が作業の進め方や結果の提示順に影響するときに JEV を先に呼びます。

- 与えられた候補からの選択
- 検索結果、取得文書、既知の作業候補の順位付け
- 定義済みの水準による優先度、緊急度、品質、リスクの評価
- 記録や証拠が条件を満たすかの確認

別のチャットでも同じ基準で JEV を使うには、次の手順で Codex の共通指示を追加してください。スキルと共通指示をどう適用するかは Codex が判断するため、すべての依頼での起動を保証する仕組みではありません。

## インストール

Git と Python 3.10 以上を用意し、次のコマンドを実行してください。[インストーラー](install.py) がスキルを配置し、既存の `AGENTS.md` の末尾に [JEV の利用条件](docs/AGENTS.fragment.md) を自動で追記します。手作業での貼り付けは不要です。

```powershell
git clone https://github.com/yoshinsk/jev_into_codex.git
python jev_into_codex/install.py
```

すでにリポジトリを取得している場合は、そのフォルダで `git pull --ff-only` を実行してから `python install.py` を実行します。更新時は同名スキルの配布ファイルを置き換えます。従来の `npx skills add` だけでは共通指示は追加されません。

TypeSafe の API キーは環境変数 `TYPESAFE_API_KEY` に設定してください。キーをリポジトリ、`.env`、コマンド引数、ログ、会話に書かないでください。

スキル本体は Python 3.10 以上だけで動きます。HTTP クライアントや TypeSafe SDK の追加導入は不要です。`uv` は文書 lint など、このリポジトリの開発・検証に使えます。

## 別のチャットにも共通の判断基準を適用する

標準の配置先は `~/.codex/skills/jev-into-codex`、共通指示の保存先は `~/.codex/AGENTS.md` です。`CODEX_HOME` を指定している場合は、そのフォルダを `~/.codex` の代わりに使います。

インストーラーはファイルがなければ作成します。既存の本文や改行はそのまま残します。`Appended` は追記済み、`Unchanged` は同じ見出しがあったため変更しなかったことを示します。以前に手動で追加した節や、追加後に編集した節も、見出しが `## JEV による判断（jev-into-codex）` なら維持します。

既存の `AGENTS.md` が UTF-8 で読み取れない場合は追記を中止します。文字コードを確認してから再実行してください。作業後は新しいチャットを開きます。共通指示が反映されない場合は、[Codex が優先して読む](https://developers.openai.com/codex/guides/agents-md) `AGENTS.override.md` に指示がないか確認してください。

検索結果の選別など、専用スキルが扱う判断はそのスキルに任せます。たとえば `jev-search` が検索結果を評価したら、同じ材料と基準で汎用スキルに再評価を依頼しません。失敗した場合も別の経路で再送しません。この使い分けは Codex への指示で、別プロセスからの同時実行を制限するものではありません。

それ以外の対象では、Codex が回答を決める前に `jev_decide.py` を実行します。外部に送信できる情報だけを使い、個人情報や顧客情報、非公開資料を含む依頼や外部送信を禁じた依頼は対象から外します。

## アンインストール

このリポジトリの直下で次のコマンドを実行してください。インストール時に `CODEX_HOME` を指定した場合は、同じ値を使います。

```powershell
python install.py --uninstall
```

配布したスキルのファイルと、ユーザーの `AGENTS.md` にある JEV の利用条件を削除します。ほかの指示や後から追加した文章は残ります。削除後に本文が空になっても `AGENTS.md` 自体は残ります。次のチャットから変更が反映されます。

- 新規インストール時には JEV の節の前後に HTML コメントを付けます。削除時はこの範囲と配布した本文を照合し、追記時に補った改行も取り除きます。前後の文章がつながる場合は改行を残します。
- 旧版や手動で追加した節にコメントがない場合は、[配布した利用条件](docs/AGENTS.fragment.md) と一致する節だけを削除します。前後の空行は残します。
- 節の中に独自の指示がある場合や配布ファイルの内容が異なる場合は、削除前に停止します。独自の指示は節の外へ移し、変更したファイルは別の場所に保存して配布時の内容に戻してから再実行してください。

利用者が追加したファイル、実行ログ、環境変数 `TYPESAFE_API_KEY`、ほかの JEV スキルは削除しません。スキルのフォルダだけを手動で削除した場合も、このコマンドで共通指示を取り除けます。

## Windows での API キーの設定

Windows のユーザー環境変数に API キーを保存します。設定ファイルの編集や `jev setup-key` の実行は不要です。

1. Windows の「環境変数」を開く。
2. 「ユーザー環境変数」で「新規」を選ぶ。
3. 「変数名」に `TYPESAFE_API_KEY`、「変数値」に TypeSafe の API キーを入力して保存する。
4. Codex を完全に終了して再起動する。

再起動すると、Codex から起動した Python にも環境変数が引き継がれます。新しく開いた PowerShell で次のコマンドを実行すると、キーを表示せずに接続を確認できます。`status` が `ok` なら、認証から API の応答の検証まで成功です。

スクリプトは `model` を省略すると安定版を指す `jev-latest` を使います。参照先は更新されるため、実際に応答したバージョンは結果の `model` で確認してください。特定のバージョンを使う場合は、[公開モデル一覧](https://docs.typesafe.ai/models) のモデル ID を `state` と同じ階層の `model` に指定します。

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
$jevSkill = Join-Path $codexDir "skills\jev-into-codex"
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

## 自動起動の確認

新しいチャットでスキル名を指定せずに、次のように依頼してください。

> 次の架空の問い合わせを最初に担当するチームを、運用・経理・営業・その他から一つ選び、理由を一文で説明してください。「今朝から全拠点で注文画面を開くとエラーになり、受注作業が止まっています。請求書の発行は通常どおりです。」

チャットの実行履歴で `jev_decide.py` が呼ばれたこと、応答の `status` が `ok` であること、選択結果が回答に反映されたことを確認します。次のコマンドで直近の実行記録も確認できます。

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
Get-Content -Encoding UTF8 (Join-Path $codexDir "logs/jev-into-codex.jsonl") -Tail 5
```

汎用スクリプトは1回の実行につき1行、記録日時（UTC）、質問の種類、モデル、処理時間（ミリ秒）、状態を追記します。時間は引数の解析後から結果を返す直前までで、再試行を含みます。成功時は応答したモデル、失敗時は指定したモデルを記録します。既知の別名やバージョン番号の形式に合わない名前は `other` と表示します。

このファイルには質問文、回答内容、質問 ID、API キー、チャット名を保存しません。専用スキルの実行は各チャットの履歴で確認してください。`dry_run` は入力確認だけ、`invalid_input` は入力エラーです。記録先に書き込めない場合は標準エラーに警告を出し、判断結果はそのまま返します。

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
python -m unittest discover -s tests -v
```

## 参照資料

- [OpenAI: Skills](https://developers.openai.com/api/docs/guides/tools-skills) — Codex はスキルの名称と説明から適合するスキルを選択します。
- [OpenAI: Plugins の Skills](https://developers.openai.com/plugins/concepts/skills) — `SKILL.md` と暗黙起動を含むスキルの役割。
- [TypeSafe: API reference](https://docs.typesafe.ai/api) — `state`、`model`、`questions`、型付き応答の HTTP 契約。
- [TypeSafe: Jev とコーディングエージェント](https://docs.typesafe.ai/introduction/coding-agents) — JEV はコーディングエージェントの LLM を置き換えず、アプリケーション内の構造化判断に使います。

## ライセンス

このリポジトリは [MIT License](LICENSE) で公開します。TypeSafe API と JEV には提供元の利用条件が適用されます。
