# Claude to Jira

Drafts agile documents with Claude and, if you ask, writes them to Jira Cloud.

**Status: prototype.** It was built in February 2026 and updated in December 2026. It has no known users, and no hosted version is online.

## The problem

Product owners write the same kinds of document again and again: personas, user stories, release notes. A general chatbot does not know the project, and its answers must be copied into Jira by hand. This tool gives Claude a description of the project with each request, asks for a fixed structure, and creates the Jira issues itself.

## What it does

| Workflow | Input | Result | Can write to Jira |
| :--- | :--- | :--- | :--- |
| Personas | Number, region | User profiles | One task |
| RICE scoring | Number of features | Scores and a North Star metric | One task |
| User stories | Theme, number | One epic and its stories, with acceptance criteria | One issue each |
| Backlog review | The 50 newest Jira issues | Health score and advice | No, read only |
| Release notes | Version, sample changelog in the code | Three versions, for three audiences | One task |
| Retrospective | Sprint number | A 4L template to discuss | One task |

There is a command line and a web dashboard. In the dashboard chat, Claude can also read the backlog and propose issues or comments. The dashboard, named A2IC (Agile AI Companion), and the answers are in French. Region, theme, version and sprint can be chosen only in the dashboard.

The sample project is **AgriConnect**, a marketplace between farmers and buyers in Guinea. Its description is in `prompts/agriconnect_context.md`.

## Decisions

- **Nothing goes to Jira by default.** The menu asks first, and the command line needs `--push-to-jira`. In the chat, Claude only proposes: each write needs a click, because text in a Jira issue could try to give Claude orders.
- **The code does the arithmetic.** Claude estimates reach, impact, confidence and effort. The RICE score is computed, never taken from the model.
- **The project description lives in one file.** Every request includes the project description, so answers can reflect its users and limits, such as weak networks and mobile money.
- **A failure must be visible.** If Jira does not answer, the tool says so instead of showing an empty backlog. If only some issues are created, it lists which ones. Refused or cut-off answers from Claude are not used.
- **Closed by default.** A hosted dashboard does not start without a login. Without one, it answers only your own computer.
- **Guests can read but not write.** Every request counts toward a personal and a site-wide daily limit, because each one costs money.

## Limits

- The workflow prompts name the sample project. To use your own, edit them too: see [Customization](docs/guides/customization.md).
- Nobody has measured the quality of the answers or the time saved. Read the drafts before you use them.
- The automated tests use fake versions of Claude and Jira. With the real Claude, only Personas was tried, once, on 2026-12-27, with an earlier version. This version has not been tested against a real Jira site.
- Hosting has not been tried since the December 2026 changes: see [Hosting](docs/guides/hosting.md).

## Run it

You need Python 3.10 or later and an [Anthropic API key](https://platform.claude.com/). Claude usage is billed to your account.

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # then add your key
```

```bash
python -m src.main --demo personas                 # needs only the Anthropic key
python -m src.main --web                           # http://localhost:5000
python -m src.main --test                          # checks Claude and Jira
python -m src.main --demo stories --push-to-jira   # creates issues in Jira
```

Jira settings are explained in [Setup](docs/getting-started/setup.md) and [Configuration](docs/reference/configuration.md).

## Tests

```bash
pytest -m "not integration"
```

They run the six workflows, the Claude and Jira clients, login, guest rights, limits and the confirmation of Jira writes against a fake network, and check for retired model names. The page itself has no automated browser tests.

## More

[Workflows](docs/guides/workflows.md) · [Architecture](docs/development/architecture.md) · [Contributing](docs/development/contributing.md) · [Troubleshooting](docs/reference/troubleshooting.md) · [Changelog](CHANGELOG.md)

MIT licence. Author: Abdoulaye Sow.
