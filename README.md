<img src="assets/icon.svg" width="64" height="64" alt="">

# mc-compact-mcp

A recipe-only MCP server with two tools for your Lidl account. Both work without a phone or appliance connection.

- `create_recipe` validates a Compact recipe and saves it as a draft. It returns the recipe ID, title, status and catalogue locale.
- `publish_private` checks that the recipe is your Compact draft, publishes it privately and verifies its saved status.

## Claude on mobile

For the remote connector, follow the [Docker Compose and Tailscale Funnel guide](DEPLOY.md) on the destination machine. The remaining setup instructions here are for local stdio clients.

## Connect your Lidl account

From this repository, with [uv](https://docs.astral.sh/uv/) installed, run the following in a terminal on your desktop.

```sh
uv sync --frozen
uv run monsieur-cuisine-cli auth login
```

Sign in on Lidl's page using the same account as the phone app. The CLI opens a Chromium window and may install Chromium on first use. To select a region, use e.g. `uv run monsieur-cuisine-cli --lang el-GR auth login`. If Chromium cannot launch, use `auth login --browser` and follow the terminal prompt. Keep credentials, redirect URLs and session files out of chat.

The server uses the [community CLI](https://github.com/fopina/monsieur-cuisine-cli)'s local session under `$XDG_CONFIG_HOME/monsieur-cuisine/session.json` (default `~/.config/monsieur-cuisine/session.json`). To use a dedicated session, pass `--session-file /absolute/path/session.json` before `auth login` and set `MC_SESSION_FILE` to that path in the server environment. Refresh rotates tokens. Avoid copying or concurrently renewing the session elsewhere. Use `uv run monsieur-cuisine-cli auth logout` to clear the default session.

## Run with an MCP client

Use the project virtual environment's absolute path as the stdio command after syncing. For clients that use JSON configuration, replace the example path with your checkout.

```json
{
  "mcpServers": {
    "mc-compact": {
      "command": "/absolute/path/mc-compact-mcp/.venv/bin/mc-compact-mcp"
    }
  }
}
```

The client must run as your desktop user. Keep approval prompts enabled for writes and commands. The server requires the caller to supply confirmation flags. These flags cannot prove a human approved the request.

## Create and review a recipe

Use `create_recipe` with the example below. The default `en-US` catalogue matches the English app interface. You can write the title, ingredients and instructions in Greek while using English units such as `g` and `tbsp`. After an interrupted write, check My Recipes before trying again.

Review the draft in My Recipes. Once approved, call `publish_private` with the returned `id` as `recipe_id`, the same `locale` and `confirmed` set to true. Treat publication as irreversible.

```json
{
  "recipe": {
    "title": "Dill yoghurt dip",
    "locale": "en-US",
    "servings": 2,
    "preparation_minutes": 2,
    "total_minutes": 3,
    "ingredients": [
      {"name": "Plain yoghurt", "amount": "150", "unit": "g"},
      {"name": "Chopped dill", "amount": "5", "unit": "g"}
    ],
    "steps": [
      {"instruction": "Weigh the yoghurt into the bowl.", "settings": {"weight_g": 150}},
      {"instruction": "Add the dill and fit the lid and measuring cup."},
      {"instruction": "Stir briefly.", "settings": {"seconds": 12, "speed": 2, "reverse": true}}
    ]
  }
}
```

Manual steps omit `settings`. Machine steps take either `weight_g` or `seconds` and `speed`, with optional `temperature_c` (0 means off) and `reverse`. The server limits heated and reverse steps to speed 3 and speeds 7–10 to ten minutes. It cannot infer bowl volume, ingredient temperature or attachment safety. Follow the [Compact manual](https://manuals.sit-connect.com/public/articlemanual/992b587c-222f-4fa9-a9a4-bb8afbec256a.pdf), including the 1.5 L fill limit.

## Development

```sh
uv run pytest -q
uv run ruff check
uv run ruff format --check
uv build
```

Tests cover the two-tool stdio interface, recipe validation, session renewal and private publication using simulated account responses. This project uses unofficial Monsieur Cuisine interfaces that may change.
