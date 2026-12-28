# 開発ツール

[English](tooling.md)

| ツール | Titrate での用途 |
| --- | --- |
| [Katsuo](https://github.com/aakashkavuru101/Katsuo) | フェーズの受入条件、テストの根拠、PR の差分をレビューし、確認結果を PR に記録します。 |
| [Agent-fast](https://github.com/aakashkavuru101/agent-fast) | 一次資料の掲載サイトの確認や根拠の収集など、ブラウザー作業を自動化します。同梱の Codex プラグインは MCP サーバーを読み取り専用モードで起動します。 |
| [Ponytail](https://github.com/dietrichgebert/ponytail) | 既存コードを調べ、受入条件を満たす最も簡潔な実装を選びます。 |
| [i-have-adhd](https://github.com/ayghri/i-have-adhd) | 結果を先に示し、必要に応じて具体的な次の作業を提示し、障害を把握しやすくします。 |

## Codex の設定

リポジトリのルートで実行します。[Titrate マーケットプレイス](../tools/codex/.agents/plugins/marketplace.json)には、Katsuo の公式プラグインと、`@aakashkavuru101/agent-fast@0.4.0` に固定した Agent-fast のローカルラッパーが含まれます。[Codex プラグインの仕様](https://developers.openai.com/plugins/build/plugins) · [Agent-fast パッケージ](https://www.jsdelivr.com/package/npm/%40aakashkavuru101/agent-fast)

```sh
codex plugin marketplace add ./tools/codex
codex plugin add katsuo@titrate
codex plugin add agent-fast@titrate

codex plugin marketplace add DietrichGebert/ponytail
codex plugin add ponytail@ponytail
codex plugin marketplace add ayghri/i-have-adhd --ref main
codex plugin add i-have-adhd@i-have-adhd

codex plugin list
```

Katsuo には Python 3 が必要です。Agent-fast には Node.js 24 以降と Chromium 系ブラウザーが必要です。Katsuo と Ponytail のライフサイクルフックを確認し、Codex の `/hooks` で信頼を設定してから新しいスレッドを開始します。フェーズレビューでは `$katsuo`、伝達支援では `$i-have-adhd` を呼び出します。ブラウザーの動作確認では、出典として挙げた公開ページを Agent-fast で開き、ページタイトルを取得します。再現性に関わる場合は使用したツールのリビジョンを記録します。[Katsuo の設定](https://github.com/aakashkavuru101/Katsuo#installation) · [Ponytail の設定](https://github.com/dietrichgebert/ponytail#install) · [i-have-adhd の設定](https://github.com/ayghri/i-have-adhd/blob/main/INSTALL.md)
