# Changelog

## [0.2.0](https://github.com/fran2889/git-ferret/compare/v0.1.0...v0.2.0) (2026-12-29)


### Features

* add --since date filter to remote and merged ([#137](https://github.com/fran2889/git-ferret/issues/137)) ([13fdb06](https://github.com/fran2889/git-ferret/commit/13fdb065b002df1f0c896387c7e3876fd9c05d8b))
* show branch age and author on remote and merged findings ([#140](https://github.com/fran2889/git-ferret/issues/140)) ([8c6a722](https://github.com/fran2889/git-ferret/commit/8c6a72212854ebc78bca998d605588d1c7580977))


### Bug Fixes

* close remaining hardening gaps ([#141](https://github.com/fran2889/git-ferret/issues/141)) ([f0e5c41](https://github.com/fran2889/git-ferret/commit/f0e5c41d9d82d3ed393902269f2d8f546fc08ddf))
* correct small code and wording inconsistencies ([#135](https://github.com/fran2889/git-ferret/issues/135)) ([d06cc7c](https://github.com/fran2889/git-ferret/commit/d06cc7cbf430c3629426c09e8ddaecb99253aa61))
* **gitcmd:** ignore git hook repository redirections ([#113](https://github.com/fran2889/git-ferret/issues/113)) ([9ae4a72](https://github.com/fran2889/git-ferret/commit/9ae4a72d45dbd261e1bad0860412b0ee60ce6a34))
* **gitops:** count repositories with only skipped remotes as stale ([#121](https://github.com/fran2889/git-ferret/issues/121)) ([778db08](https://github.com/fran2889/git-ferret/commit/778db085b4769f098d52c07373cb0d74a086b7e3))
* handle unreadable and symlinked directories in discovery ([#130](https://github.com/fran2889/git-ferret/issues/130)) ([8733901](https://github.com/fran2889/git-ferret/commit/8733901e147469095444353bab865d97f79067ff))
* **makefile:** run targets in the uv environment ([#104](https://github.com/fran2889/git-ferret/issues/104)) ([bfddf60](https://github.com/fran2889/git-ferret/commit/bfddf60a85069ddeeec87a87066f8fcd80671c41))
* report local upstreams honestly ([#142](https://github.com/fran2889/git-ferret/issues/142)) ([b7b24c2](https://github.com/fran2889/git-ferret/commit/b7b24c2d1038d5be6dd24b47a895090eabe28834))
* **report:** preserve fetch history for local-only repositories ([#60](https://github.com/fran2889/git-ferret/issues/60)) ([171b0d9](https://github.com/fran2889/git-ferret/commit/171b0d9e157cac52d8600672d4ea070bdffdaa88))
* stop listing refs that are not remote branches ([#131](https://github.com/fran2889/git-ferret/issues/131)) ([c30b4d9](https://github.com/fran2889/git-ferret/commit/c30b4d963e3602b9b05ac3989848c3f56f1e6b37))
* stop reporting repacks as fetch time ([#136](https://github.com/fran2889/git-ferret/issues/136)) ([e279a60](https://github.com/fran2889/git-ferret/commit/e279a600d85fa4524a28ab4abd4f523a2e7ae087))


### Performance Improvements

* **gitops:** batch local branch state into one for-each-ref pass ([#139](https://github.com/fran2889/git-ferret/issues/139)) ([e3a7120](https://github.com/fran2889/git-ferret/commit/e3a7120fa77c3d0bb831ce6083174c7550dd3ccb))


### Documentation

* add branch slug and prefix rules ([#95](https://github.com/fran2889/git-ferret/issues/95)) ([f4a6f2d](https://github.com/fran2889/git-ferret/commit/f4a6f2da3e6cae812697cca0227d82015ab53a31))
* add the comment rules to AGENTS ([#103](https://github.com/fran2889/git-ferret/issues/103)) ([e696c4f](https://github.com/fran2889/git-ferret/commit/e696c4fcb372d7f59864a1fc5237f09b28847736))
* align GitHub issue and PR templates ([#149](https://github.com/fran2889/git-ferret/issues/149)) ([3f5ab30](https://github.com/fran2889/git-ferret/commit/3f5ab30faa8a80f1b623c2e4dcd7f14d34392508))
* **contributing:** restructure contributor guide ([#80](https://github.com/fran2889/git-ferret/issues/80)) ([86f4122](https://github.com/fran2889/git-ferret/commit/86f4122979e9bac5e2d5abe3bbdd1b64c9650dbb))
* describe local as reporting every local branch ([#124](https://github.com/fran2889/git-ferret/issues/124)) ([ad20847](https://github.com/fran2889/git-ferret/commit/ad208470b3bb85114ef203702939870813e3101b))
* split agent and contributor guidance ([#110](https://github.com/fran2889/git-ferret/issues/110)) ([a9af690](https://github.com/fran2889/git-ferret/commit/a9af69054bce103cc18d39f389649330623c8b73))
* state the issue title rule in CONTRIBUTING ([#109](https://github.com/fran2889/git-ferret/issues/109)) ([a545afc](https://github.com/fran2889/git-ferret/commit/a545afc1f3d8395f737a4b9b21912ff2871b137b))
* tighten the readme ([#111](https://github.com/fran2889/git-ferret/issues/111)) ([f449247](https://github.com/fran2889/git-ferret/commit/f449247a5d0eb93ba7afa738d9c71bf48de9fdd2))

## 0.1.0 (2026-12-03)


### Features

* add --quiet to hide clean repositories and unmerged branches ([#54](https://github.com/fran2889/git-ferret/issues/54)) ([d33d342](https://github.com/fran2889/git-ferret/commit/d33d34248dc281e090c8cfeac377bf3c2ad660f0))
* add config loading, identity resolution, and whitelist globbing ([eb0ec3e](https://github.com/fran2889/git-ferret/commit/eb0ec3e2ab96985d3254ddbd86658b0748d26632))
* add fetch, base ref resolution, and branch listing ([a8aef6f](https://github.com/fran2889/git-ferret/commit/a8aef6f142db45babcf540b1967bd9ba6090829e))
* add local branch and worktree analysis ([d438e53](https://github.com/fran2889/git-ferret/commit/d438e53f2cdac8092e02f689ad69800f42d42ae4))
* add markdown report and CLI entry point ([62ab2c5](https://github.com/fran2889/git-ferret/commit/62ab2c5427eedf88708c2f8519d590e279ac1b25))
* add packaging and git subprocess seam ([5f12296](https://github.com/fran2889/git-ferret/commit/5f1229697327bde1785e9664f854ddd76cd6544d))
* add remote branch filtering and safe-to-delete gating ([6e31fb5](https://github.com/fran2889/git-ferret/commit/6e31fb56b4da4d2f3dabeb445f11a9a44965996f))
* add repository and worktree discovery ([7c69c8a](https://github.com/fran2889/git-ferret/commit/7c69c8adb5bb3a9bd61e77212e9596c59c310bf7))
* add shared finding and report models ([6668ed0](https://github.com/fran2889/git-ferret/commit/6668ed0008cd9076b4f353f9e3bc85cfbacd929f))
* add tree-based merge verdict analysis ([66a88ce](https://github.com/fran2889/git-ferret/commit/66a88ce71548c91b1c4071a57706e54376a0acfb))
* **cli:** add --version and adopt project setup conventions ([#11](https://github.com/fran2889/git-ferret/issues/11)) ([c1eb380](https://github.com/fran2889/git-ferret/commit/c1eb3803a2f9335d6df3ca1d26d10909629de64c))
* **cli:** fast-forward unchecked-out branches ([#55](https://github.com/fran2889/git-ferret/issues/55)) ([10d90d9](https://github.com/fran2889/git-ferret/commit/10d90d9fff345053ad4669351dee44a2d03c0007))
* detect IntelliJ shelves in local scans ([#53](https://github.com/fran2889/git-ferret/issues/53)) ([fcad9a5](https://github.com/fran2889/git-ferret/commit/fcad9a5adcb59ca25abceb9ffe666d5ba6532efa))
* make branch filters repeatable ([#38](https://github.com/fran2889/git-ferret/issues/38)) ([ed4af97](https://github.com/fran2889/git-ferret/commit/ed4af9702c3a09a139292fe868b092e07942a073))
* report deletion verdicts with one emoji per status ([152cb2c](https://github.com/fran2889/git-ferret/commit/152cb2cbf0f38946153336298d67fda199db9184))


### Bug Fixes

* **cli:** fetch each repository as its analysis starts ([#43](https://github.com/fran2889/git-ferret/issues/43)) ([a9eabc3](https://github.com/fran2889/git-ferret/commit/a9eabc33c6ad5ce71723153061610ca36c373f74))
* **cli:** give bad config and failed runs their documented exit codes ([#42](https://github.com/fran2889/git-ferret/issues/42)) ([21b14b7](https://github.com/fran2889/git-ferret/commit/21b14b7b08b9b4f9e216bc6ee1aa74ac074a123b))
* **cli:** make usage errors one line and make publishing retryable ([#2](https://github.com/fran2889/git-ferret/issues/2)) ([63cb432](https://github.com/fran2889/git-ferret/commit/63cb43209c63b56dc46a1b27c67605b4cefab286))
* **cli:** stop the run when git cannot be executed ([#41](https://github.com/fran2889/git-ferret/issues/41)) ([5ac22aa](https://github.com/fran2889/git-ferret/commit/5ac22aa7bd78dcecd4b7b1f85b41d42f2553b26b))
* **cli:** write the report as UTF-8 regardless of console locale ([#40](https://github.com/fran2889/git-ferret/issues/40)) ([bdd26ed](https://github.com/fran2889/git-ferret/commit/bdd26ed419bebcbcd70aac91bd15a223f0427d87))
* match author and branch filters case-insensitively ([#56](https://github.com/fran2889/git-ferret/issues/56)) ([7fa2b39](https://github.com/fran2889/git-ferret/commit/7fa2b398cfc49c9eb8e42d19661a52bd7be5db20))
* report a linked worktree once, under its main repository ([c94ee88](https://github.com/fran2889/git-ferret/commit/c94ee88a9dc1e15bdd74a0e81789f6a546208ac4))
* report a missing remote in `remote` and `merged` too ([15d0fbc](https://github.com/fran2889/git-ferret/commit/15d0fbc14db5e162a84b9f376507ae74f150b96b))
* report fresh clones accurately and usage errors as exit 1 ([4bdc27d](https://github.com/fran2889/git-ferret/commit/4bdc27ddaa122103fefb25626aacb3348a3d77b8))
* **report:** a repository with no remote is not stale ([#44](https://github.com/fran2889/git-ferret/issues/44)) ([117a5b8](https://github.com/fran2889/git-ferret/commit/117a5b81a782d5602d9db69696bc58e1771150f2))
* **report:** drop the title and widen the emoji gap ([#75](https://github.com/fran2889/git-ferret/issues/75)) ([0bf10c1](https://github.com/fran2889/git-ferret/commit/0bf10c1570d46c89969ce00319e7f14b259327b4))
* **report:** unify emoji width and spacing ([#79](https://github.com/fran2889/git-ferret/issues/79)) ([c3e5159](https://github.com/fran2889/git-ferret/commit/c3e5159d6b146473bbee8131c5b5dbd814a524fb))
* resolve base ref after fetching and mark unfetched state stale ([7ea46f2](https://github.com/fran2889/git-ferret/commit/7ea46f2c8873a9f7c83bee945d22abec31ed3e7d))
* state the real stale count in the warning, over the whole run ([ed8aa16](https://github.com/fran2889/git-ferret/commit/ed8aa16b4e9fc64c910c2b3268f838b2b87977fc))
* stop calling a repository with commits "no commits yet" ([486d9cc](https://github.com/fran2889/git-ferret/commit/486d9cc05a1a8a078c9a9d51d2847007c3db769b))
* stop claiming `local` skipped a branch analysis it still runs ([4ad3a24](https://github.com/fran2889/git-ferret/commit/4ad3a24e8b3c285148dfe701ad1aeb73f6495dcb))
* surface fetch failures instead of discarding them in the CLI ([793de32](https://github.com/fran2889/git-ferret/commit/793de329a72df8b73dc442dddbc39fd8be03b814))
* treat a no-upstream local branch as unpushed in the deletion gate ([ef6cd36](https://github.com/fran2889/git-ferret/commit/ef6cd3633058a381c319417231ddb5a8caa3e80b))


### Documentation

* add AGENTS.md for AI agents ([#31](https://github.com/fran2889/git-ferret/issues/31)) ([978a5f0](https://github.com/fran2889/git-ferret/commit/978a5f0f8c2cb8b34032cd1611c85589211b2418))
* add git-wombat design document ([57110ab](https://github.com/fran2889/git-ferret/commit/57110ab1fc68421b557592c0024a3563e50c67d8))
* add git-wombat implementation plan ([e40bf62](https://github.com/fran2889/git-ferret/commit/e40bf62e60837194da75080bb4d60a1599019f4c))
* add user-facing README ([a5406c4](https://github.com/fran2889/git-ferret/commit/a5406c42bd50d16cc6d200c3b416fc8780fe4c91))
* consolidate the contributor guides ([#30](https://github.com/fran2889/git-ferret/issues/30)) ([ce567eb](https://github.com/fran2889/git-ferret/commit/ce567eb9da93ce365eb1e6d92bb3ea868f6583aa))
* cover running the checkout with uv and uvx ([817a534](https://github.com/fran2889/git-ferret/commit/817a5347de031f450427b4016ccf3f20c4997c3f))
* declare GPL-3.0-only licence ([8ec8168](https://github.com/fran2889/git-ferret/commit/8ec81688125ea12bcf88fa56b449b57b75d6196b))
* describe deletion verdicts and the streamed report layout ([aad87a5](https://github.com/fran2889/git-ferret/commit/aad87a5c2717c733f23ead118be1675ef0e3599b))
* document the development workflow and add badges ([6e4b280](https://github.com/fran2889/git-ferret/commit/6e4b280435bd24bd4b59bf92915806a0b84333d3))
* document venv setup from scratch and recovering a broken one ([46e40d8](https://github.com/fran2889/git-ferret/commit/46e40d8d702babed22f2bf5891b6b4adaa844059))
* **github:** restructure issue and PR templates and centralize body rules ([#70](https://github.com/fran2889/git-ferret/issues/70)) ([9f94599](https://github.com/fran2889/git-ferret/commit/9f9459970879d631434b87ea4e72faad53573b2e))
* restructure README and contributor guidance ([#76](https://github.com/fran2889/git-ferret/issues/76)) ([a7cb09c](https://github.com/fran2889/git-ferret/commit/a7cb09cf9f67e8962aa320329704c27c9a7b53a2))
* tidy module docstrings ([ce3982e](https://github.com/fran2889/git-ferret/commit/ce3982e7b8606314c0393c4844c14624dba0b750))


### Continuous Integration

* force the first release to 0.1.0 ([#78](https://github.com/fran2889/git-ferret/issues/78)) ([0247db6](https://github.com/fran2889/git-ferret/commit/0247db6c96e693d575703fc68bd67fb3962e4e95))
