---
name: jev-into-codex
description: "Automatically and proactively call Jev, without waiting for an explicit $jev-into-codex mention, whenever the next action depends on a bounded semantic judgment over supplied non-sensitive evidence: select, rank, route, classify, score, or verify candidates against defined criteria. Skip deterministic computation, generation, unbounded strategy, secrets, and irreversible authorization."
license: MIT
---

# Jev による自動判断

このスキルが選択されたら、ユーザーが `$jev-into-codex` を指定していなくても、次の行動を決める前に Jev で意味判断を行う。対象は、与えられた候補からの選択、候補の順位付け、定義済み基準での分類・採点、証拠の十分性または条件成立の確認である。Codex は候補・基準・実行を担当し、Jev は狭く定義した判断だけを返す。

## 呼ぶ条件

次のいずれかがあり、その結果によってツール、調査、処理経路、提示順が変わる場合に使う。

- 既知の候補から一つまたは複数を選ぶ
- 候補を関連度・優先度・適合度で並べる
- 定義済みの水準でリスク、緊急度、品質などを採点する
- 文書、検索結果、記録が特定条件を満たすかを確認する

数値計算、日時比較、文字列生成、コード生成、候補を持たない戦略立案、複数段の推論には使わない。送金、削除、公開、本番変更などの不可逆操作について、Jev の結果を実行許可として扱わない。API キー、認証情報、個人情報、顧客データ、秘密として扱う情報は送らない。

## 実行手順

1. 状態を必要最小限に絞り、候補と基準を Codex 側で明示する。候補外があり得る `Choice` には `other` または `none` を含める。
2. 一問一義で `choice`、`score`、`noul` を定義する。独立した質問は同じリクエストにまとめる。
3. スキルバンドルにある `scripts/jev_decide.py` に JSON を渡す。Codex の作業ディレクトリを前提にした相対パスは使わず、スキルの絶対パスを解決する。Windows では次のように実行する。API キーは `TYPESAFE_API_KEY` の環境変数からだけ読む。キーをファイル、コマンド引数、標準出力、ログへ書かない。

   ```powershell
   $jevSkill = Join-Path $env:USERPROFILE ".codex\skills\jev-into-codex"
   python (Join-Path $jevSkill "scripts\jev_decide.py") --input request.json
   ```

   `--dry-run` は API を呼ばず、リクエストの型、サイズ、機密情報ゲートを確認する。

4. `status: "ok"` の場合だけ `answers` を読む。`Choice` と `Score` は `confidence` と確率分布を確認し、用途ごとの業務規則で次の処理を決める。`Noul` は真である確率を返すため、別の質問型の確信度を流用しない。
5. `unavailable`、`invalid_response`、`blocked_sensitive`、低確信度、候補外の回答では判断を自動実行しない。既存の決定的ロジック、追加の証拠収集、Codex の推論、または人の確認へ戻す。

Jev の回答は型が正しいことを示すだけで、内容の正しさや権限を保証しない。外部への書き込み・送信・破壊的操作は、ユーザーの承認と既存の安全手順に従う。

## 出力の扱い

Jev を呼んだ事実が利用者の判断に影響する場合だけ、選択結果、確信度、適用したフォールバックを簡潔に報告する。内部的なルーティングや無害な候補選択は、不要に会話へ露出させない。Jev が使えなかったことを「判断不要」と読み替えない。

API 契約が必要な実装変更では、最新の [TypeSafe API reference](https://docs.typesafe.ai/api) を確認する。
