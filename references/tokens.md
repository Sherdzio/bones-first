# Fewer tokens, same rigour

The idea comes from Cloudflare's [Code Mode](https://blog.cloudflare.com/code-mode-mcp/): give the model a way to **search** and a way to **execute**, and keep everything in between out of the conversation. This skill does the same with command output, without any service.

| Instead of | Do |
|---|---|
| running a command and reading all it prints | `bones.py run COMMAND`: exit code, error lines, last lines |
| running it again to find one line | `bones.py out N --grep WORD` or `--lines 200-240` |
| ten tool calls, each result read by the model | one script that does all ten steps and prints the answer |
| pasting files into a brief | naming the path; the reader opens what it needs |
| loading 50 tool definitions | one tool to search them, one to run them (that is Code Mode) |
| reading web pages as HTML | asking for Markdown: `curl -H "Accept: text/markdown" URL`, where the site supports it |

Limits:
- It saves on long output and long chains of steps. A single short command saves nothing.
- Never shorten what has to be read in full. `read_fully` still means every line.
- If the shown lines do not explain a failure, search the stored output. Do not guess.
