# Development tools

[日本語](tooling.ja.md)

| Tool | Use in Titrate |
| --- | --- |
| [Katsuo](https://github.com/aakashkavuru101/Katsuo) | Review phase acceptance criteria, test evidence, and the PR diff. Record the quality result in the PR. |
| [Agent-fast](https://github.com/aakashkavuru101/agent-fast) | Automate browser tasks such as reading source portals and capturing evidence. The included Codex plugin starts its MCP server in read-only mode. |
| [Ponytail](https://github.com/dietrichgebert/ponytail) | Inspect existing code and favor the simplest implementation that meets the acceptance criteria. |
| [i-have-adhd](https://github.com/ayghri/i-have-adhd) | Put the result first, give bounded next actions when needed, and make blockers easy to scan. |

## Codex setup

Run from the repository root. The [Titrate marketplace](../tools/codex/.agents/plugins/marketplace.json) includes the upstream Katsuo plugin and a local Agent-fast wrapper pinned to `@aakashkavuru101/agent-fast@0.4.0`. [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins) · [Agent-fast package](https://www.jsdelivr.com/package/npm/%40aakashkavuru101/agent-fast)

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

Katsuo uses Python 3. Agent-fast requires Node.js 24 or newer and a Chromium-based browser. After reviewing the Katsuo and Ponytail lifecycle hooks, trust them in Codex's `/hooks` UI and start a new thread. Invoke `$katsuo` for phase review and `$i-have-adhd` for the communication skill. To verify browser setup, ask Agent-fast to open a cited public source and report its page title. Record the tool revisions used when they affect reproducibility. [Katsuo setup](https://github.com/aakashkavuru101/Katsuo#installation) · [Ponytail setup](https://github.com/dietrichgebert/ponytail#install) · [i-have-adhd setup](https://github.com/ayghri/i-have-adhd/blob/main/INSTALL.md)
