# ウェブ品質診断

**ウェブサイトの改善点を、ひと目で。**

依存ライブラリ不要のローカルHTML診断ツール。診断結果を優先度別に整理して、改善方法まで確認できます。

[公開デモでレポートを試す](https://unify-bot.github.io/web-quality-audit/)

```mermaid
flowchart LR
 A[診断ファイルを開く] --> B[優先度を選ぶ]
 B --> C[診断項目を開く]
 C --> D[改善方法を確認]
```

## できること

| 診断 | 内容 |
| --- | --- |
| 検索対策（SEO） | タイトル・説明文・見出し・検索除外 |
| 利用しやすさ | 画像の代替文・フォームラベル・見出し階層 |
| リンク | ページ内リンク・重複ID・混在コンテンツ |
| 表示性能 | HTML容量・画像サイズ・同期スクリプト・取得時間 |

優先度・カテゴリ・キーワードで絞り込み、JSON / HTMLへ出力。画面で読み込んだファイルは端末内で処理します。

## すぐ試す

Python 3.11以上。ダウンロードしたフォルダで実行します。既存レポートは上書きしません。

```sh
python -B -m webquality --file examples/sample.html --json report.json --html report.html
```

生成した `report.json` を `index.html` の「診断ファイルを開く」で選択します。

自分が運用・検査を許可された公開URLの確認もできます。任意の同一オリジンリンク検査は `--check-links` を追加します。

```sh
python -B -m webquality --url https://your-authorized-site.com/
```

## 安全性・検証

通信先の非公開IP・認証情報・非標準ポートを拒否し、TLSを検証。取得HTMLは最大2 MiB、リンク確認は最大8件、外部スキャンを行う公開APIではありません。

- Python回帰テスト：15件合格
- Chrome：320 / 390 / 1280 px のオフライン操作検証済み
- 200項目の合成データで絞り込み処理の中央値 **147.9 → 35.2 ms（約76%短縮）**。ローカルの測定値であり、実サイトの通信速度ではありません。

```sh
python -B -m unittest discover -s tests -v
```

静的HTMLの点検を補助するツールであり、検索順位・WCAG適合・Core Web Vitalsの保証ではありません。

[詳しい使い方と仕様](docs/technical.md) · [MITライセンス](LICENSE)
