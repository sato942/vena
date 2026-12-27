# Contributing to Vena

Bug reports, documentation improvements and code contributions are welcome. Open an [issue](https://github.com/sato942/vena/issues) for a bug or a proposal. Send a pull request to `main` for a change.

This repository covers personal chat, Guard and optional Hosting. See the [client build guide](https://github.com/sato942/vena/tree/main/client) for Windows work. Guard commands below run from the repository root.

## Keep real groups private

Use the [isolated demo](README.md#try-the-demo-from-windows-source) to reproduce problems. Include your operating system, Python version, Vena version, steps and expected result. Use fictional names and messages. Never attach your `state/` folder, real invitations, identity keys, access tokens or private conversations.

## Before a pull request

- Keep each change focused. Show the effect on a sample group. For interface changes, include a small-screen screenshot and check both themes.
- Keep moderation in Preview on startup. Automatic replies and alerts have separate opt-ins. Test changes with sample data or a fake SDK.
- Follow the [development notes](docs/development.md) to run the checks. Mention anything you could not test.
- Include any new runtime files in `tools/build_release.py`. Keep secrets, local profiles and build output out of Git.

## License

By submitting a contribution, you agree to license it under the [GNU Affero General Public License, version 3 only](LICENSE) (SPDX `AGPL-3.0-only`). Contribute only work that you have the right to provide under these terms. You retain copyright in your contributions.

## Forks and branding

Use the Vena name to identify the project and credit its contributors. If you distribute a fork, make its origin clear and avoid implying endorsement by Vena or SimpleX Chat. We recommend a distinct name and icon for independently maintained versions. The software license grants no trademark rights.

For a modified deployment, point the source offer at the corresponding source of your build. See [release instructions](docs/development.md#source-links).
