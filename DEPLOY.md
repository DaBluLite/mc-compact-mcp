# Claude on mobile via Tailscale Funnel

Run these commands **only on the destination Linux machine**. Use a non-root account with Docker Engine and Docker Compose v2.20 or newer, Bash, and Python 3. The images support amd64 and arm64. Use the same user for every step. No host Tailscale install, router port forwarding, phone bridge or separate domain is required.

This is a **single-user public endpoint**. Claude connects from Anthropic's cloud. Tailscale terminates HTTPS on port 443 and forwards requests to the recipe container on shared loopback. Docker publishes no host ports. Anyone with the MCP bearer key can create drafts and privately publish Compact drafts in your account. Only use a personal connector and keep Claude's write approvals enabled.

## First run

From the extracted project directory, run the following.

```sh
./deploy.sh init
```

This generates a random 256-bit key, builds the recipe image and starts a dedicated Tailscale node. Follow the Tailscale sign-in link in the container logs. Approve the node if required, then press Ctrl-C to leave the logs. The container keeps running. If the link expires, rerun init. Limit the node's tailnet permissions to what you need.

```sh
./deploy.sh login el-GR
```

The login region can differ from the recipe catalogue. Open the Lidl sign-in URL in a trusted desktop browser. Paste the final callback URL beginning with `lidl-com.monsieur-cuisine.companion://` into the **terminal** when prompted. Keep the URL out of chat. If the browser hides the callback, use the alternative below.

<details>
<summary>Alternative for headless hosts</summary>

On a trusted computer with a desktop browser and uv, create a **new** session dedicated to this deployment. Substitute your SSH destination. The receiving directory must already exist from init.

```sh
tmp=$(mktemp -d)
uvx monsieur-cuisine-cli@0.0.6 --lang el-GR --session-file "$tmp/session.json" auth login
scp "$tmp/session.json" user@server:/path/to/mc-compact-mcp/.runtime/lidl/session.json
```

After a successful transfer, delete that temporary session and its companion ID from the desktop. Never reuse the local T3 session. Refresh rotates tokens. On the host, ensure the session belongs to your deployment user and has mode 600.

</details>

```sh
./deploy.sh up
./deploy.sh check
```

The first command waits for authenticated MCP discovery and anonymous rejection before enabling Funnel. Follow any Tailscale approval link to enable HTTPS certificates, MagicDNS and Funnel. Rerun up if prompted. Copy the printed URL ending in `/mcp`. The check command tests the two-tool interface on loopback and prints Funnel status. It does not write recipes or validate the Lidl session against the live service.

Allow time for public DNS and the certificate to propagate. From outside your tailnet, test the printed URL without credentials. Expect **HTTP 401** and a Bearer challenge. If you see another response, investigate before entering the key.

```sh
curl -i https://YOUR-NODE.YOUR-TAILNET.ts.net/mcp
```

## Connect Claude

1. On [Claude's Connectors page](https://claude.ai/settings/connectors), add a custom web connector using the exact HTTPS URL from up. Use the default HTTPS port and include `/mcp`.
2. Select **API key** as the sign-in method and **Authorization: Bearer** as the delivery method. Override auto-detection if necessary. Read the key privately on the host with `cat .runtime/access/key`. Paste only its 64 hexadecimal characters into the credential field. Claude supplies the Bearer prefix. Never use your Lidl token or a Tailscale key here.
3. On Android, sign in to the same Claude account and enable the connector under **+ → Connectors**. Ask Claude to list the available tools without calling them. Expect `create_recipe` and `publish_private`.
4. For a first write, ask for a draft in the English catalogue with Greek instructions. Verify it in My Recipes before approving private publication. If a write times out, check My Recipes before retrying.

[Claude connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Funnel prerequisites and CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel) · [Tailscale Docker settings](https://tailscale.com/docs/features/containers/docker/docker-params)

## Operations

- Run `./deploy.sh rotate` to replace the MCP key, then update Claude's saved credential. To revoke access immediately, run `./deploy.sh down` and remove `.runtime/access/key` before the next init. Init will generate a new key.
- Run `./deploy.sh down` to take the deployment offline. This preserves the Tailscale volume and the private `.runtime` directory. For a restart after down, run `./deploy.sh init`, leave the logs, then `./deploy.sh up`. Funnel's background configuration persists with the Tailscale node. Rebuild changes with `./deploy.sh up` while the node is running.
- To disable Funnel permanently while the node is running, use `docker compose exec tailscale tailscale funnel reset`, then run down. Remove the dedicated node in the Tailscale console when decommissioning.
- For an expired Lidl session, rerun login and up. Keep `.runtime` and the Tailscale state volume private. Both hold sensitive credentials. The key is mounted read-only and the session directory is writable for token rotation. Neither is included in the Docker build.
- The server accepts authenticated Streamable HTTP POST requests to `/mcp`. It limits requests to 256 KiB and 60 authenticated requests per minute across the deployment, including health checks. Authentication failures bypass this quota to prevent anonymous clients blocking valid writes. This is not a DDoS protection service.
- Image digests and Python dependencies are pinned. Review and refresh them periodically. The recipe API is unofficial and can change.
