---
name: jev-into-codex
description: "Automatically and proactively call Jev, without waiting for an explicit $jev-into-codex mention, whenever the next action depends on a bounded semantic judgment over supplied non-sensitive evidence: select, rank, route, classify, score, or verify candidates against defined criteria. Skip deterministic computation, generation, unbounded strategy, secrets, and irreversible authorization."
license: MIT
---

# Jev による自動判断

このスキルを読み込んだら、ユーザーが `$jev-into-codex` を指定していなくても、次の行動を決める前に Jev を呼び出す。Codex が候補と判断基準を示し、Jev に候補の選択や順位付け、分類、採点、根拠が十分かどうかや条件を満たすかどうかの判断を依頼する。結果に応じて次の処理を実行するのは Codex である。

## 呼ぶ条件

次のいずれかがあり、その結果によって回答、ツール、調査、処理経路、提示順が変わる場合に使う。

- 既知の候補から一つまたは複数を選ぶ
- 候補を関連度・優先度・適合度で並べる
- 定義済みの水準でリスク、緊急度、品質などを採点する
- 文書、検索結果、記録が特定条件を満たすかを確認する

数値計算、日時比較、文字列生成、コード生成、候補を持たない戦略立案、複数段の推論には使わない。送金、削除、公開、本番変更などの不可逆操作について、Jev の結果を実行許可として扱わない。API キー、認証情報、個人情報、顧客データ、秘密として扱う情報は送らない。

## 実行手順

最初に同じ材料と判断基準での結果があれば再利用する。検索結果の選別など専用スキルがある場合はそちらだけで判断し、失敗時も同じ内容を再送しない。専用スキルの対象外なら、結論を出す前に以下の手順で実際に API を呼ぶ。説明の読み込みや `--dry-run` は判断に含めない。

入力例（標準入力に渡す JSON。実際の依頼に合わせて置き換える）

```json
{"state":"全員がログインできない","questions":{"route":{"type":"choice","instructions":"担当を選ぶ","criteria":{"ops":"サービス障害","other":"その他"}}}}
```

`questions` は質問 ID をキーとするオブジェクト。各質問の `instructions` に判断基準を示す。単一選択は `choice` の `criteria` に候補と説明の対応表を、採点は `score` に低い順の評価基準の配列を渡す。真偽は `noul` を使う。

1. 状態を必要最小限に絞り、候補と基準を Codex 側で明示する。候補外があり得る `Choice` には `other` または `none` を含める。
2. `choice`、`score`、`noul` のいずれかを選び、質問ごとに一つの判断を求める。互いに独立した質問は同じリクエストにまとめる。モデルの指定がなければ `model` を省略し、既定の `jev-latest` を使う。
3. 読み込んだ `SKILL.md` のあるフォルダを基準に `scripts/jev_decide.py` の絶対パスを求め、標準入力または `--input` で JSON を渡す。以下は Windows で `.codex` にインストールした場合の例。API キーは環境変数 `TYPESAFE_API_KEY` からだけ読み、ファイル、コマンド引数、標準出力、ログに書かない。

   ```powershell
   $jevSkill = Join-Path $env:USERPROFILE ".codex\skills\jev-into-codex"
   python (Join-Path $jevSkill "scripts\jev_decide.py") --input request.json
   ```

   `--dry-run` を付けると、API に送信せずに入力の型とサイズを確認し、機密情報の可能性がある文字列を検出する。

4. `status: "ok"` の場合だけ `answers` を読む。`Choice` と `Score` は `confidence` と確率分布を確認し、用途ごとの業務規則で次の処理を決める。`Noul` は真である確率を返すため、別の質問型の確信度を流用しない。
5. `unavailable`、`invalid_response`、`blocked_sensitive` が返った場合や、確信度が低い場合、回答が候補にない場合は、結果に基づく処理を自動で実行しない。既存のルールを適用するか、根拠を追加で集めるか、Codex の推論や人による確認に切り替える。

Jev の回答は型が正しいことを示すだけで、内容の正しさや権限を保証しない。外部への書き込み・送信・破壊的操作は、ユーザーの承認と既存の安全手順に従う。

## 出力の扱い

Jev の利用がユーザーの判断に影響する場合だけ、選択結果、確信度、代わりに使った判断方法を簡潔に報告する。内部での処理の振り分けや影響のない候補選択は必要がなければ報告しない。Jev が使えない場合も、必要な判断は省略しない。

API の仕様に関わる実装を変更するときは、最新の [TypeSafe API reference](https://docs.typesafe.ai/api) を確認する。
