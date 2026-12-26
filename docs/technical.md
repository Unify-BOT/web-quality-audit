# ウェブ品質診断：詳しい使い方

## 診断の方法

Python 3.11以上と、ダウンロードしたツールのフォルダを用意します。外部ライブラリの導入は不要です。

| 操作 | 指定する引数 |
| --- | --- |
| 手元のHTMLを診断 | `--file ファイル名` |
| 公開サイトを1件診断 | `--url URL` |
| ファイルの基準URL指定（通信なし） | `--base-url URL` |
| 同一オリジンのリンク応答確認（最大8件） | `--check-links` |
| JSON形式で診断結果を保存 | `--json 出力先` |
| ブラウザで読めるHTML形式で保存 | `--html 出力先` |
| 使い方を表示 | `--help` |

```sh
python -B -m webquality --file examples/sample.html --json report.json --html report.html
```

出力先に同名ファイルがある場合は上書きしません。標準出力のJSONは他のツールから使えるよう、項目名や優先度の内部識別子を英語のまま維持しています。ブラウザで開くレポートや画面は日本語です。

検査を許可された対象のみに利用してください。公開URLは、HTTP(S)の標準ポートで利用可能なものだけを検査します。公開デモはブラウザへのファイル読み込み専用です。外部サイトを直接取得する機能はありません。

## 診断対象

- **検索対策**：ページタイトル・説明文・主要見出し・検索除外設定・正規URL（canonical）。
- **利用しやすさ**：文書の言語・画像の代替テキスト・フォームラベル・リンク名・見出し階層。
- **リンク**：ページ内リンク・重複ID・混在コンテンツ。任意で同一オリジンのリンク応答を確認。
- **表示性能**：HTMLの容量・画像の表示領域・同期外部スクリプト・HTML取得時間。

要修正、要確認、改善候補、検出なしの4段階で結果を整理しています。要修正でも、サイトの設計意図に合っているか確認してから変更してください。

## 安全性と制限

- 非公開・予約IPや認証情報付きURL、標準以外のポート、混在DNS応答を拒否します。
- 転送ごとに検証し、承認した数値IPへ直接接続します。TLS証明書の確認を省略しません。
- Cookie・プロキシ・圧縮応答は利用しません。UTF-8 HTMLのみ対応します。
- HTML最大2 MiB、転送4回まで、各通信5秒、全体25秒の期限。DNS待機も制限します。
- リンク検査は最大8件、同一オリジンのHEAD通信のみです。クエリを含むリンク、既知の操作パスを除外します。権限やメソッド拒否は未確認です。
- 端末のネットワーク自体に問題がある場合は、別途ネットワーク側の制限が必要です。
- 診断結果には対象URLのパスなどが含まれるため、外部へ共有する前に確認してください。

このツールは静的HTMLの検査です。JavaScriptで生成した要素、CSS、読み上げ環境、画像内容、実際の読み込み速度、検索順位、サイト全体の巡回は評価しません。検索除外、空の代替テキスト、見出し数などが適切かは手動で確認してください。

## 検証

```sh
python -B -m unittest discover -s tests -v
node --check app.js
node --check sample.js
```

任意のブラウザ検証と性能測定にはWindows版ChromeとPlaywrightが既に導入された環境を使います。

```sh
python -B tests/browser_smoke.py
python -B tests/benchmark_view.py
```

## 参考資料（公式）

- [Google：検索結果のタイトル](https://developers.google.com/search/docs/appearance/title-link)
- [Google：検索除外の指定](https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag)
- [W3C：画像の代替テキスト](https://www.w3.org/WAI/tutorials/images/)
- [W3C：入力欄のラベル](https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions)

MITライセンス。正式なライセンス原文はリポジトリのLICENSEにあります。
