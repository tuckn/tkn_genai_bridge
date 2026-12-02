# 変更履歴

## 0.11.0 — 未リリース

- README に「使い分け（エージェントCLIの直接呼び出しとの違い）」節を追加し、自作 Python CLI の構造化推論部品として本ライブラリを使う場面と、AIエージェント間の自律作業委譲で `codex`・`claude`・`agy` CLI を直接呼び出す場面の境界、および補助 CLI の位置づけを明記。

- CLI接続で、専用一時フォルダの削除に失敗しても、呼び出しの結果を変えないように修正。Windowsでは、接続先のCLIが残した子プロセスやウイルス対策ソフトがフォルダを使っていると削除できず、届いていた回答を捨てて `local_io` の失敗にしていました。利用側は、同じ内容をもう一度送ることになっていました。修正後は、回答をそのまま返して記録も `succeeded` にし、接続先が失敗していた場合はその失敗（`code`・利用量・`process_diagnostics`）をそのまま返します。削除できなかったフォルダは、名前だけをWARNINGログに書いて残し（ログの出力に失敗しても結果は変えません）、作成したプロセスの終了後に、次のプロセスの最初のCLI呼び出しで削除します。
- `local_io` を、送信前の失敗と分かるようにしました。CLI接続が、CLIを起動する前のファイル操作（実行ファイルの確認、専用一時フォルダの作成、スキーマ・画像の書き込み、同梱の指示文の読み込み）に失敗した場合は、`submission_unknown` は `false` のままで、メッセージにも生成を送信していないと書きます。Ollamaで同梱の指示文を読めない場合も、生成の要求は送信していません（`local_only` のモデル情報の照会は、その前に行われます）。この場合は、再試行しても二重に課金されません。独自アダプターなどから `OSError` がそのまま出た場合の `local_io` は、送信したかを判断できないため `submission_unknown` を `true` に変更しました。`local_io` を無条件に再試行している利用側は、`submission_unknown` が `false` の場合に限ると安全です。`retryable` は従来どおり `false` です。
- 利用側で古いBridgeコミットを固定している場合は、この修正を含むコミットへ依存を更新してください。設定スキーマ・依存パッケージ版は変更しません。確認は接続先CLIを置き換えた自動テストと、Windowsで別プロセスがフォルダを使っている状態の再現で行い、実際の接続先CLIでの生成は行っていません。

- Claude Codeの起動時に環境変数 `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` を渡し、auto memoryを無効化。Claude Codeは会話を保存しない設定でも起動フォルダごとに `~/.claude/projects/<フォルダ名>/memory/` を作るため、呼び出しごとの専用一時フォルダの数だけ空のフォルダが増えていました。Codex・Copilot・Antigravityへ渡す環境変数は変更しません。既に増えたフォルダは削除しません。

- 専用一時フォルダの名前に作成したプロセスIDを含め、プロセスごとの最初のCLI呼び出しで、作成したプロセスが終了済みのフォルダを削除。強制終了ではPythonの後片付けが動かず、画像を含む一時フォルダが残っていました。プロセスIDを含まない旧形式のフォルダは作成元を判定できないため削除しません。利用側で古いBridgeコミットを固定している場合は、この修正を含むコミットへ依存を更新してください。

- 利用側アプリの推奨構成を、Bridge の共有設定を読まずにアプリ自身の設定（例: `genai_profiles`）から `Profile` を作り、`Runtime(profile, profile_name=...)` へ直接渡す方式に変更。README・Python API・接続仕様の例と `examples/use_runtime.py` を `load_profile()` に依存しない形へ更新し、利用側アプリだけのインストールで動作する構成を説明します。`load_config()` / `load_profile()` と設定スキーマ1.1.0は変更しません。

- `load_config()` / `load_profile()` に `include_user=False`、CLIに `--no-user-config` を追加。CLIでは `--no-project-config` と併用し、`config_file` / `--config` のアプリ専用設定だけを読み込めます。省略した層は読み取り・検証せず、設定元にも含めません。明示ファイルの欠落・不正はエラーになり、共有設定へフォールバックしません。既定の追加マージは維持し、`user_file` と `include_user=False` の併用は拒否します。設定スキーマ・依存パッケージ版は変更しません。

- Antigravity CLI 1.4.12の画像読取イベント `read_file` / `Path` に対応。従来の `view_file` / `AbsolutePath` も受理し、全画像の絶対パス・完了状態・エラーなしの確認を維持します。GPT-6.1 SolとGemini 4 Argon（Medium）の2画像比較を追加し、旧GPT-6 Solを比較対象から外しました。

- 要求したEffort levelを `GenerationPlan.reasoning_effort` と成功・生成失敗の `GenerationRecord.reasoning_effort` に追加。CLIの通常表示とJSON、Python APIで取得できます。未指定・旧記録は `null` とし、接続先の実際の採用値を推測しません。既存の `--reasoning-effort` / `load_profile(..., overrides={...})` による指定方法をREADMEと参照仕様へ追加し、設定の上書き・接続先への引き渡し・戻り値を回帰テストで確認します。

- Copilot CLI 1.0.105の引数契約に対応。1.0.103で廃止された `--no-remote` を除去し、非対話実行ではリモート制御が利用できない公式仕様に基づき代替操作は追加しません。履歴同期の抑止は `--no-remote-export` から現行の `--sync-session=off` へ置換。旧CLIの互換保証・版分岐・再試行は追加しません。
- Copilotのテキスト・画像入力で既存の非対話・ツール拒否・カスタム指示／組み込みMCP制御・シェルなし起動を維持。コマンド全体と、引数エラーのstderrが公開ログへ漏れずPython APIへ引き継がれる回帰テストを追加。CLI異常終了の案内に引数互換性と私有の `process_diagnostics` の確認を追加。実CLIの確認は `--help` のみで、実生成は行っていません。
- 利用側で古いBridgeコミットを固定している場合は、この修正を含むコミットへ依存を更新してください。Python APIの `ProviderError.process_diagnostics.stderr` でCLIの具体的なエラーを取得できます。診断本文の無条件ログ出力は行わず、必要な呼び出し元だけが私有ローカル記録へ保存します。設定スキーマ・依存パッケージ版は変更しません。

- **CLI出力契約の変更**: `generate`、`generate --dry-run`、`config init` とすべてのエラーの既定stdoutを `key=value` 一覧へ統一。機械処理用JSONは `--json` で出力します。`config list` の通常表示は維持します。
- `--json` をコマンドの前後と多段サブコマンド間で指定可能に。引数・設定・入力検証・実行エラー、中断も選択形式で返し、進捗と診断はstderrへ分離。`--quiet` / `--verbose` はログ量だけを制御します。
- 失敗時の確認対象パスをCLIの `error.paths` へ分離。取得済みの失敗記録・再試行メタデータは保持し、予期しない例外は本文を公開しない安全なエラーへ変換します。中断は終了コード130です。
- 結果の全項目とパスを省略せず表示し、制御文字はエスケープ。情報量を省略しないため `--full-output` は追加しません。Python APIの戻り値、保存・通信JSON、dry-runの契約と既存の終了コード0/1/2の意味は維持します。
- このリポジトリ内でJSONを解析するCLIテストに `--json` を追加。依存パッケージの版・設定スキーマ1.1.0は変更しません。

- Windows の npm 版 GitHub Copilot CLI を、検出した shim の配置とパッケージ情報から自動解決。x64 / ARM64 のネイティブ本体をシェルなしで起動し、`cli.executable` の絶対パス指定を不要に。既存の明示指定と PATH 上のネイティブ実行ファイルを優先し、解決失敗時は探索先・理由・対処方法を表示。

## 0.10.1 — 2026-10-19

- CLI異常終了・タイムアウト時に、終了コード、stderr末尾、Codexのerror/turn.failedイベントを `GenAIError.process_diagnostics` で返します。各本文は最大16,384文字と切り詰めフラグを保持します。
- 診断本文は例外文字列・repr・通常ログ・GenerationRecord・補助CLIのJSONには含めません。必要な呼び出し元だけが私有のローカル記録へ保存します。生成成功時の要求・応答処理は変更しません。

- `config show` を廃止し、`config list` に変更。既定では1行1項目の `key=value` を表示し、Windowsパスをそのままコピーできます。従来の構造化JSONは `config list --json` で取得できます。
- 設定確認のログをINFOレベルへ変更。解決後の設定、設定元・スキーマ版・移行の有無は両形式で確認でき、設定の読み取りだけを行います。
- 補助CLIは `uv tool install . --reinstall` で更新してください。既存の自動処理で `config show` のJSONを使用している場合は `config list --json` に置き換えてください。設定スキーマは1.1.0を維持します。

## 0.10.0

- GitHub Copilotの `GenerationRequest.images` / `--image` に対応。Copilot CLIの `--attachment` へ画像を指定順に渡し、重複も保持。
- 画像は専用一時フォルダに元ファイル名を含まない連番で保存し、成功・失敗後に削除。dry-runでは保存・送信しない。
- 既存のツール制限、JSON検証、画像ハッシュ記録を維持。画像ありではJSONLの成功resultと最後の完全なassistant.messageを使い、途中の案内文を除外。応答モデルIDはそのメッセージの報告値を使用し、token利用量は不明のまま保持。
- 画像対応モデルと `--attachment` 対応のCopilot CLIが必要。利用側アプリのBridgeも0.10.0以降へ更新し、補助CLIは `uv tool install . --reinstall` で更新してください。

## 0.9.1

- Ollamaの画像対応モデル `qwen3.5:9b` を選べる組み込み `local-vision` プロファイルを追加。ローカル限定、思考出力無効、出力2,048 token・コンテキスト16,384 tokenを初期値に設定。
- 共通の画像説明プロンプト・JSON Schemaと、CLI／Python APIでの利用手順を追加。既存設定やモデルの取得状態は変更しません。
- 補助CLIは `uv tool install . --reinstall` で更新できます。利用側アプリのBridgeも0.9.1以降へ更新してください。共有設定スキーマ1.1.0は変更なし。

## 0.9.0

- Claude Code・Antigravityで `GenerationRequest.images` と補助CLIの `--image` に対応。
- Claude Codeは標準入力のbase64画像ブロックとstream-json応答を使用。最終resultから構造化出力・モデル・利用量を取得し、途中失敗の利用量も保持。
- Antigravityは専用一時フォルダの連番画像を絶対パスで渡し、全画像の読取完了を確認。未確認の場合は `image_read_failed` で停止し、取得済み利用量は失敗記録に保持。
- 画像なしの入力方式、dry-runの読み取り専用動作、画像の指定順・重複・ハッシュ記録を維持。GitHub Copilotの画像入力は引き続き未対応。
- 利用側アプリのBridge依存と補助CLIを0.9.0以降へ更新・再インストールしてください。共有設定スキーマ1.1.0は変更なし。

## 0.8.0

- `ImageInput.from_file()` / `ImageInput(data=..., media_type=...)` と `GenerationRequest.images` を追加。複数のPNG・JPEG・WebPを指定順に添付可能。
- Codexの画像添付と、LiteLLM経由のOllama・Azure OpenAI画像入力に対応。その他のBridgeアダプターは実行前に `unsupported_images` で停止。
- 補助CLIに複数回指定できる `--image` を追加。dry-runは画像を検証するだけで、通信・認証・一時保存を行わない。
- プラン・成功／失敗記録に画像のハッシュ・形式・サイズと `input_sha256` を追加。元パスや画像本体は記録しない。
- 画像ありの事前入力token概算は既定で `null`。利用側がテキストと画像を含む総推定値を指定可能。実行後は従来どおり接続先の報告値を使用。
- テキスト入力と共有設定スキーマ1.1.0を維持。旧記録の新フィールドは空リスト／`null`。新フィールドを使うアプリと記録の読み手はBridge 0.8.0以降へ更新し、`input_tokens` の `null` を扱ってください。
- 画像付きの生成結果を再利用する際は `input_sha256` も比較してください。補助CLIと利用側アプリのBridge依存を更新・再インストールする必要があります。

## 0.7.1

- Claude CodeのJSON Schema互換性を修正。CLIへ渡すコピーからルートの `$schema` 宣言だけを除き、元のDraft 2020-12による出力検証・生成条件の記録は維持。
- 同梱サンプルのスキーマを使う回帰テストを追加。認証情報・プロファイル設定は変更しない。

## 0.7.0

- Google Antigravity CLI（`agy`）の `antigravity` provider と `antigravity-default` 設定例を追加。
- 標準入力のNDJSON、JSON Schema出力、推論設定、実行ファイル検出、dry-run・生成条件ハッシュに対応。
- 最終resultの累計利用量を取得し、失敗・タイムアウト時は既知小計として保持。指定モデル名を応答モデル名へ代用しない。
- LiteLLM経由のAPI接続と外部CLI起動の役割を明記。設定スキーマは1.1.0を維持。
- `antigravity` を含む共有設定を使う環境はBridge 0.7.0以降へ更新が必要。旧版はこのproviderを拒否するため、補助CLIと利用側アプリの依存関係を更新・再インストールしてください。

- 特定アプリ向けの移行ガイドを削除し、共通の組み込み手順をREADME、更新時の注意点を変更履歴、詳細な契約を既存リファレンスへ統合。

## 0.6.0

- `Usage.completeness` と `known_subtotal`、公開モデル `TokenCounts` を追加。Codexの完了ターンを集計し、途中失敗・非ゼロ終了・タイムアウト時は総量と既知小計を区別。
- 一部しか判明していない利用量の金額は `usage_incomplete` として不明を返し、未取得分を0や事前概算で補完しない。
- `Runtime.plan()` / `estimate_tokens()` に利用側の入力token推定値と方法名を指定可能に。追加のtokenizer依存・取得通信はなく、既定の推定方法は維持。
- 補助CLIにdry-run専用 `--estimate-input-tokens` / `--estimate-input-method` を追加。
- `ProviderError` と補助CLIのエラーJSONに `http_status` / `retry_after_seconds` を追加。HTTPの `Retry-After` は秒数・日時の両形式に対応。
- 自動待機・再試行・予算管理は追加せず、引き続き利用側が判断。設定スキーマは1.1.0を維持。
- 部分利用量、タイムアウト時の情報保持、独自推定値、実SDK経由のHTTPエラーのテストと利用ガイドを追加。

### 0.6.0へ更新する場合

新しい引数・例外フィールド・利用量形式を使うアプリは、Bridgeの依存バージョンを0.6.0以降へ更新してください。
共有設定・利用側設定は自動で変更されません。

- 保存・集計処理で `usage.completeness` と `known_subtotal`、欠測の `null`、コストの `unavailable_reason` を保持してください。部分利用量の既知小計を総量として扱わないでください。
- 新形式の記録は、追加フィールドを受け付けない旧版のモデルには読み込めません。記録を読み取る側も更新し、独自の保存形式への変換処理を確認してください。
- 旧記録に完全性の指定がなく、直下にtoken数があれば総量として `complete` を補います。旧版の途中失敗で失われた情報は復元できないため、再計算には元データの確認が必要です。
- HTTPエラーの待機目安を使う場合も、再試行回数・待機期限・予算・重複送信を利用側で判断してください。

詳細は [利用量の完全性](docs/reference/costs.md#総量既知小計完全性)、[実行記録の保存](docs/reference/api.md#拡張と保存)、[例外の契約](docs/reference/api.md#例外) を参照してください。

## 0.5.0

- 通信不要のtoken概算と参考額を `Runtime.plan()` / `generate --dry-run` に追加。
- 通貨・基準日・キャッシュ方針を持つ `TokenPricing` とモデル別 `Profile.pricing`、再計算用 `estimate_cost()` を追加。
- 成功・失敗の実行記録に、計算時のtoken・単価を含む `cost_estimate` を保持。未設定・欠測・不整合は理由付きの不明として返す。
- キャッシュ書込tokenと入力の集計範囲をusageに追加。Claudeの元の入力値を保持し、計算時にキャッシュ分を扱う。
- 補助CLIにdry-run専用 `--estimate-output-tokens` を追加。予算・停止判断は引き続き利用側が担当。
- 設定スキーマ1.1.0。1.0.xの読み込みを継続し、既存設定は書き換えない。
- README・設定/API仕様・移行ガイドとコスト計算のテストを更新。

## 0.4.0

- 不正なJSON、途中終了、拒否、本文欠落、SDK後処理失敗でも、取得済みのモデル・利用量を失敗記録へ保持。
- Codex・Claude Codeの非ゼロ終了時も、読み取れる標準出力のモデル・利用量を保持。
- Azure認証オブジェクトをRuntime内で再利用し、コンテキスト管理と `close()` で解放。注入したbackend・コールバックの所有権は利用側に維持。
- 実行記録とオフライン計画にBridge版、プロファイル名、認証情報を除く生成条件のハッシュを追加。設定スキーマは1.0.0を維持。
- LiteLLMの依存境界、外部通信拒否、失敗記録、認証の再利用・解放の回帰テストを拡充。
- README・Python API・移行ガイド・実行サンプルを更新。

## 0.3.0

- README、組み込みガイド、サンプルの記載を整備。

## 0.2.0

- azure-identityを標準依存に含め、認証方法によらず `uv tool install .` でインストールできる構成へ統一。
- Ollama・Azure OpenAIの生成要求をLiteLLM Python SDK経由へ変更。CLI接続は専用アダプターを継続。
- 公開Python API、接続プロファイル、設定スキーマ1.0.0を維持。
- SDKの遅延読み込み、同梱メタデータの利用、再試行・キャッシュ・外部コールバックの抑止。
- ローカルモデルの事前確認、元の応答による完了判定・利用量記録、JSON Schema検証を維持。
- 実SDKと模擬通信による回帰テスト、外部通信を拒否したプロセスでの検証を追加。

## 0.1.0

- Codex、Claude Code、GitHub Copilot、Ollama、Azure OpenAI の共通呼び出しAPI。
- 共有接続プロファイル、設定元の表示、安全な設定作成。
- JSON Schema 検証、オフライン計画、実行情報、標準化した例外。
- 日本語 README と既存CLIの移行ガイド。
