# Install bento with Claude Code

Open Claude Code in an empty folder, on the machine bento will run on, and say:

> Install bento from https://github.com/tenishai/bento and connect yourself to it. Follow
> docs/install-with-claude-code.md in that repo.

Claude does the steps below and stops where it needs you. These are yours to do:

- Give the box its model, on its first page.
- If the box has sign-in: put its password in `.env`, start Claude Code from a shell where you ran the
  `export` line Claude gives you, and sign in to kobo from Claude Code's `/mcp` menu when step 6 asks.
- If the box has sign-in and you want ergon: also sign in to ergon-setup from the `/mcp` menu in step 6, log in to ergon in step 8, and
  restart Claude Code once more.
- If you want ergon: enter the GitHub token and approve the plan, on the box's setup page. With your
  own account's token, the verdict on a pull request you open is a comment, because GitHub doesn't let an
  account approve its own. For real approvals, use a second account's token.

**Never paste a key, token or password to Claude.** They go into a page of the box, or that `.env` file.

## Which model

| You have | What you do on kobo's first page |
|---|---|
| An Anthropic API key | Pick Anthropic and paste the key |
| A model server of your own (Ollama, LM Studio, llama.cpp, vLLM) | Pick the server kobo found, or type its address |
| Only a Claude subscription | It signs in Claude Code, not the box's agents. The box needs one of the two above |

The model has to be able to call tools. A small one may manage simple requests and fail longer ones.

## For Claude: the steps

Do them in order. After each, check that it worked before you go on, and tell the person what you found
in a sentence. If a check fails, use the [guide's troubleshooting](guide.md#troubleshooting) and say what
the log says. Don't guess at a fix, and don't delete the `bento-data` volume or the `config` folder: they
hold everything the person has made.

1. **Check the machine.** Docker has to run and allow `--privileged`. The box needs about 11 GB of disk
   and 3 GiB of memory. On a Mac it's tested with colima (`colima start --memory 4`); Docker Desktop is
   untested. Ports 8080 and 8081 have to be free. With sign-in, check the ports in `BENTO_LISTEN` and `CHAT_LISTEN` instead once step 3 has set them; without a `CHAT_LISTEN`, 8081 is still used. If a container named `bento` or a volume named `bento-data` is already there,
   stop and ask: this may be an upgrade, which the [guide](guide.md#upgrade) covers.
2. **Ask two questions.** Will bento be used only on this machine, or from others too? For others it needs
   [sign-in and https](guide.md#sign-in-and-https). And do they want ergon (step 8)? On a box with sign-in, ergon or its setup page being on adds the claude-code sign-in, and other programs on their computer can then use ergon as them; tell them so when you ask, and see [Log Claude Code in to ergon](guide.md#log-claude-code-in-to-ergon). Asking now lets step 6
   add what this box needs before step 6's restart of Claude Code. That is kobo's server, and ergon's setup server if they want ergon, on either kind of box.
3. **Get it and start it.** `git clone https://github.com/tenishai/bento && cd bento`. For sign-in, copy
   `.env.example` to `.env` and fill in the settings that section of the guide names, all but
   `ADMIN_PASSWORD`: the person puts that in themselves, and the box won't start without it. If they want
   ergon on a box with sign-in, also set `CHAT_LISTEN` and `CHAT_URL` as [Chat](guide.md#chat) shows
   (the same host as `ROOM_URL`, https, a port of its own): Chat is off without them, and then there is
   no way to set ergon up. When they say the password is there, `docker compose up -d`.
4. **Wait until it's healthy:** `docker inspect -f '{{.State.Health.Status}}' bento`, every 15 seconds.
   The first start takes 4 to 6 minutes after the download. After 10 minutes, read the newest file in
   `config/logs/` and look for `FAILED`.
5. **Hand over for the model.** Ask the person to open the box (<http://127.0.0.1:8080>, or its
   `ROOM_URL`) and answer the first page from the table above. A server on this same machine is
   `host.docker.internal` to the box, not `localhost`, and on Linux it has to listen on more than
   `127.0.0.1` ([why](guide.md#a-model-server-on-this-machine)). Wait until they say it's done.
6. **Connect yourself** to the box. The commands are below; the guide's [Connect your assistant](guide.md#connect-your-assistant) section has the background.
   Claude Code loads a new server when it starts, so step 6 ends with a restart. Add every server that is ready by then before it. With sign-in, ergon itself comes later, in step 8, with one more restart. The commands use `--scope user` because Claude Code otherwise ties a server to the folder it was added in, and the person may restart it in another one. It makes the tools available in all their projects on this machine.

   On a box with no sign-in where they want ergon, add ergon's setup tools too, in the same block. This
   keeps the GitHub token out of the chat; Claude Code saves the box's setup token in its own settings, on
   this machine. The box is healthy (step 4), so the token is there. If the box uses another port, use it in both commands:

   ```sh
   claude mcp add --scope user --transport http kobo http://127.0.0.1:8080/mcp
   claude mcp add --scope user --transport http ergon-setup http://127.0.0.1:8080/work/setup/mcp --header \
     "Authorization: Bearer $(docker exec bento sh -c 'kubectl -n ergon-setup get secret ergon-setup-keys -o jsonpath={.data.token} | base64 -d')"
   ```

   While the second command runs, anyone logged in to this machine can see the token in its process list.

   On a box with no sign-in where they don't want ergon, run only the first command.

   On a box with sign-in, first make Claude Code trust the box's certificate authority. Have the person
   run this, in the shell they start Claude Code from, in the bento folder, before the restart:

   ```sh
   export NODE_EXTRA_CA_CERTS="$PWD/config/ca.crt"
   ```

   and add the same line to their shell profile, with the full absolute path to `config/ca.crt`. The
   export is what makes the restart pick up the box's CA; the profile line is what keeps it working in
   later shells. Then run the command with the box's own `ROOM_URL`. If they want ergon, add its setup
   endpoint too, in the same block. It takes the same login as ergon itself: the public client `claude-code`,
   and the box's metadata URL, which has to be named because kobo answers the well-known OIDC addresses with its
   own web page. Use plain quotes exactly as written:

   ```sh
   claude mcp add --scope user --transport http kobo <ROOM_URL>/mcp
   claude mcp add-json --scope user ergon-setup '{"type":"http","url":"<ROOM_URL>/work/setup/mcp","oauth":{"clientId":"claude-code","authServerMetadataUrl":"<ROOM_URL>/dex/.well-known/openid-configuration"}}'
   ```

   Then the person restarts Claude Code with `claude --continue`, in the folder where they first opened it, so it keeps this conversation. On a box with sign-in they do that from the shell with the export. On a box with sign-in only, they then run `/mcp`, choose **kobo**, choose **Authenticate**, sign in, and press **Allow**, because kobo's tools don't work until they have signed in. On that same box, if ergon-setup was added, they then run `/mcp`, choose **ergon-setup**, choose **Authenticate**, sign in, and press **Grant Access**, because the setup tools don't work until they have signed in. A box with no sign-in needs no login. Last, they say "carry on with installing bento".

7. **Prove it works.** List the agents with kobo's tools. Offer to make one, ask it something, and show
   the person its answer. If the first message gets "The room did not answer", the agent is still starting:
   wait 15 seconds and ask again. That answer is the first time the model is used, so a wrong key or address shows up
   here and not before.
8. **Set up ergon,** and skip this step if they don't want it: developers that write code on a GitHub repo
   and reviewers for its pull requests. Its setup tools were added in step 6, on either kind of box, so no
   second restart is needed yet.

   Call `setup_status` and `propose_plan`, and give the person the link it returns. They enter the
   GitHub token and approve on that page themselves: don't open it for them. On a box with no sign-in, don't read them the
   one-time code. When they say they approved, call `plan_status` and report what it says.

   On a box with sign-in, once the plan is approved and finished, connect Claude Code to ergon itself, with the
   box's own `ROOM_URL`. It is the same login and the same metadata URL as ergon-setup. Run this one, with
   plain quotes exactly as written:

   ```sh
   claude mcp add-json --scope user ergon '{"type":"http","url":"<ROOM_URL>/work/mcp","oauth":{"clientId":"claude-code","authServerMetadataUrl":"<ROOM_URL>/dex/.well-known/openid-configuration"}}'
   ```

   The login is the person's to run, not yours: Claude Code runs commands with no terminal, and the login won't start
   without one. Have them run this themselves, in the shell with the export:

   ```sh
   claude mcp login ergon
   ```

   Once the login succeeds, the person restarts Claude Code once more, with `claude --continue` from the shell with the export, so it
   loads ergon. **This last restart is needed:** without it the ergon tools don't appear, and it looks broken
   when it is not. Tell them that Claude Code's login to ergon does not survive a restart of the box (kobo's login does), so after one they have to sign in
   again from inside Claude Code: run `/mcp`, choose **ergon-setup** (and **ergon** as well, if it is set up), then choose **Authenticate**. A login run in a separate terminal does not reach the running session. Otherwise the connection is dead and
   they won't know why.

   Tell them what the login means: Claude Code shows a grant-access page, but
   [other programs on their computer can skip it](guide.md#log-claude-code-in-to-ergon) while their browser is
   signed in, and use ergon as them. If the box had ergon before an upgrade, the setup tools need no plan, only the setup page on (with `ERGON_SETUP=off` or no Chat, turn it on first), but ergon's own tools need a
   plan approved first (`update_ergon` will do, even when the version is unchanged) (see the same section).

   Then tell them how to give ergon work: on a box with sign-in, you can give ergon work with its own tools; with no sign-in they ask in Chat. Either way, paste in the issue's text, open the pull
   request from the branch the developer pushes once the work is done (if it stops with a question, answer it
   and ask for a developer to carry on), then ask for the reviewers to check it. See [ergon](guide.md#ergon).
9. **Say what they have:** the box's address, the Chat link in its sidebar if Chat is on (with sign-in, only when `CHAT_URL` is set), where the data is (the
   `bento-data` volume and the `config` folder), and `docker compose stop` to stop it.
