# Python API

## 接続プロファイルの作成

`Profile(...)` または `Profile.model_validate(settings)` で作った接続プロファイルは、Bridge の設定ファイルを読みません。
利用側アプリは自身の設定（例: `genai_profiles`）から `Profile` を作り、`Runtime(profile, profile_name=name)` に渡します。
共有設定・CWD 設定の有無や内容に影響されず、利用側アプリだけのインストールで動作します。
設定例と注意点は [README](../../README.md#利用側アプリの設定に接続先を持たせる) を参照してください。

## 設定ファイルの選択

`load_config(*, config_file=None, include_user=True, include_project=False, cwd=None, user_file=None, overrides=None)`
は解決済み設定と `sources` / `field_sources` を返します。
`load_profile(name=None, *, config_file=None, include_user=True, overrides=None)` はプロファイルを返します。
どちらも既定はユーザー共通設定を読み、CWD 設定を省略します。
`load_config()` だけは `include_project=True` で CWD 設定も追加できます。

アプリ専用設定だけを使うには `config_file=Path(...)` と `include_user=False` を指定します。
組み込み既定値と明示した `overrides` は適用します。`config_file` 単独は従来の追加マージです。
`load_config(user_file=..., include_user=False)` は競合エラーになります。
`load_config()` の overrides は設定全体、`load_profile()` の overrides は選択したプロファイルの構造です。
読み込み順序、エラー、Python・CLIの使用例は [設定仕様](configuration.md#共有設定とアプリ専用設定の選択) を参照してください。

## 生成とオフライン計画

`Runtime(profile)` は設定を検証しますが、コンストラクターでは通信・認証・書き込みを行いません。
`GenerationRequest(prompt=..., output_schema=..., schema_name=..., images=[...])` を渡して使います。
`images` は省略可能で、既存のテキスト入力の呼び出し方を維持します。

| 操作 | 動作 |
| --- | --- |
| `runtime.plan(request)` | 入力を検証し、ハッシュ・token概算・参考額を返す |
| `runtime.plan(request, output_tokens=1000)` | 出力tokenの仮定値を指定。生成条件・上限の設定は変更しない |
| `runtime.plan(request, input_tokens=4200, input_tokens_method="local-tokenizer-v1")` | 利用側の入力推定値を使用。Bridgeで余裕分を重ねて加算しない |
| `estimate_tokens(request, profile, output_tokens=1000)` | 入力済みリクエストの粗いtoken概算。完全な入力検証には `plan()` を使用 |
| `estimate_cost(usage, pricing)` | token数と参考単価から再計算。生成を呼び出さない |
| `runtime.plan(request, check_executable=True)` | CLIの実行ファイル確認も追加。プロセスは起動しない |
| `runtime.generate(request)` | 生成を1回要求し、出力を検証して返す |
| `runtime.close()` | Runtimeが所有する認証オブジェクトを解放。同じRuntimeを再利用しない |

`plan()` は生成、認証、モデル確認、書き込みを行いません。
APIの認証情報やモデルの利用可否までは確認できません。
LiteLLM SDKの読み込みも行いません。
`input_tokens` は0以上の整数で、入力の指示文・スキーマ・必要な余裕分を含む最終推定値です。
`input_tokens_method` は記録用の識別名で、省略時は `caller-supplied`。入力値と併用してください。
`estimate_tokens()` も同じ引数に対応します。値・方法名・入力元・Bridgeの追加余裕分は `TokenEstimate` に残ります。
独自tokenizerの呼び出しは利用側が担当します。テキストのみで未指定時は従来のUTF-8バイト数による概算です。
詳しくは [入力推定値の契約](costs.md#生成前の確認) を参照してください。
`generate()` は同期処理です。
同じRuntimeの並列呼び出しには対応しません。
1回の呼び出しで外部CLIやサービスが内部的に何回のモデル呼び出しを行うかは、接続先が管理します。

連続した生成では `with Runtime(profile) as runtime:` の内側で `generate()` を繰り返します。
Azure認証オブジェクトは最初の生成で作られ、同じRuntime内で再利用されます。
トークン取得は毎回認証オブジェクトに委ね、有効期限・更新をSDKに処理させます。
`with` を抜けると成功・失敗にかかわらず解放します。`close()` は複数回呼んでも問題ありません。
解放後の `plan()` / `generate()` / コンテキストへの再入場は `runtime_closed` で停止します。
補助CLIと付属サンプルはこの終了処理を行います。

## 入力の契約

プロンプトは空白だけを許さない文字列です。
JSON Schema は root の `type: object` が必須です。
`schema_name` は英数字・アンダースコア・ハイフンの1〜64文字、既定値は `generated_output` です。

スキーマの方言は Draft 2020-12 です。
`$schema` を書く場合は `https://json-schema.org/draft/2020-12/schema` を使ってください。
ローカルの `#/$defs/...` やアンカー参照を使用できます。
外部参照、`$id`、動的参照は拒否し、スキーマ検証のための外部取得を行いません。

出力は JSON オブジェクト1つに限定します。
Markdown の囲み、説明文、重複キー、NaN、Infinity はエラーです。
生成された値は元のスキーマで検証し、スキーマを緩めて成功扱いにはしません。
`format` はインストール済み jsonschema の FormatChecker が提供する検証を適用します。
追加ライブラリを要する format の保証が必要なら、利用側でも検証してください。

## 画像入力

画像入力の対応範囲と操作例は[接続仕様](providers.md#画像入力の対応範囲と使い方)、モデルの認識結果と使い分けは[VLM比較レポート](vision.md)を参照してください。

`ImageInput.from_file(path)` はローカルファイルを読み込み、`ImageInput(data=bytes, media_type=...)` は
メモリ上の画像を受け取ります。PNG (`image/png`)・JPEG (`image/jpeg`)・WebP (`image/webp`) に対応し、1枚20 MiB以下です。
拡張子ではなくファイル先頭のシグネチャとMIME形式を照合します。画像全体のデコード検証は行わないため、破損やモデル側の制限は生成時にエラーになる場合があります。
URL・data URL文字列の入力、画像生成、変換、縮小、OCRはこのAPIの対象外です。

`images` は `list[ImageInput]`。プロンプトの後に指定順の画像を渡し、同じ画像を複数回指定しても削除しません。
全体図と詳細図などの役割や対応は、利用側がその順序に合わせてプロンプトに書いてください。
読み込み後は元ファイルを参照せず、固定したバイト列を `plan()` と `generate()` で共用します。
ファイル更新を反映する場合は `ImageInput` を再作成してください。

全6プロバイダーのアダプターが画像入力に対応します。モデルの画像対応は利用側で確認してください。
Copilotは0.10.0以降で対応し、一時画像をCLIの `--attachment` で渡します。対応CLIが必要です。
ファイル読み込み失敗は `image_io`、ファイル形式・サイズ違反は `invalid_image` です。
直接 `ImageInput(...)` を構築した場合の型・形式違反はPydanticの `ValidationError` です。

`plan()` は画像を保存・送信しません。Codex・Copilot・Antigravity実行時は専用の一時フォルダへ連番で画像を保存し、成功・失敗後に削除します。
Claude Codeはbase64画像ブロックを標準入力の `stream-json` で渡し、画像の一時保存は行いません。
Antigravityは一時画像の絶対パスを指示し、`view_file`（`AbsolutePath`）または `read_file`（`Path`）の完了イベントを全画像について確認します。
確認できない場合は `ProviderError(code="image_read_failed")` となり、取得済みの利用量は失敗記録に保持します。
これは画像読取の完了確認であり、回答の認識精度を検証するものではありません。CLI独自の履歴・保持方針は各サービスに従います。
API接続は画像をbase64化して要求内に含め、外部URLから取得しません。`local_only` の制約は画像にも適用されます。
プラン・成功記録・生成失敗記録の `images` は、指定順の `ImageMetadata` (`sha256`, `media_type`, `size_bytes`) です。
元パス・ファイル名・画像バイト列・base64本文はこれらの記録に含めません。入力オブジェクト自体の保存・ログ出力は利用側の責任です。

`input_sha256` はプロンプトと、順序・重複を含む画像メタデータの正規化JSONのSHA-256です。
画像の変更・追加・削除・順序変更も再利用判定へ反映するため、`schema_sha256` と `generation_settings_sha256` に加えて比較してください。
`prompt_sha256` は引き続きテキストのみ、`generation_settings_sha256` は生成条件のみを表します。
0.7以前の記録を読み込む場合、`images` は空リスト、`input_sha256` は `null` になります。
旧記録の `null` は入力一致を確認できたことを意味しません。

画像ありで入力推定値を省略した場合、`TokenEstimate.input_tokens` は `null`、方法名は `image-input-unestimated-v1` です。
単価が設定済みでも事前参考額は `usage_missing` で不明となります。`input_tokens` を指定する場合はテキストと画像を含む総量を渡してください。
実行後のtoken・参考額は従来どおり、接続先が報告した利用量から求めます。

## 戻り値と実行記録

`GenerationResult.data` が検証済みのオブジェクトです。
`GenerationResult.record` は以下の情報を持ちます。

| フィールド | 意味 |
| --- | --- |
| `provider` | 接続先の識別子 |
| `requested_model` | 設定したモデル名。Azureではデプロイ名 |
| `reasoning_effort` | 要求したEffort level。未指定・旧記録は `null`。接続先の実際の採用値ではない |
| `response_model` | 応答に含まれるモデル名。未取得は `null` |
| `usage` | token総量、入力の集計範囲、`completeness`、`known_subtotal` |
| `cost_estimate` | 参考額・通貨・基準日付き単価・計算に使ったusage。旧記録の未記載は `null` |
| `started_at` | UTCオフセット付きの開始時刻 |
| `duration_seconds` | この呼び出しの実測経過秒数 |
| `status` | `succeeded` または `failed` |
| `error_code` | 失敗の分類。成功時は `null` |
| `prompt_sha256` | 入力プロンプトのUTF-8 SHA-256 |
| `schema_sha256` | キー整列したJSON表現のSHA-256 |
| `input_sha256` | プロンプトと指定順の画像メタデータのSHA-256。旧記録は `null` |
| `images` | 指定順の画像ハッシュ・MIME形式・バイト数。画像なし・旧記録は空リスト |
| `bridge_version` | 生成に使用したBridgeのバージョン |
| `profile_name` | 選択した設定プロファイル名。直接構築して名前未指定なら `null` |
| `generation_settings_sha256` | 認証情報を除いた生成条件のSHA-256 |

`bridge_version`、`profile_name`、`generation_settings_sha256` と `reasoning_effort` は `GenerationPlan` にも含まれます。
`reasoning_effort` は成功記録と、`GenAIError.record` の生成失敗記録で同じ設定値を保持します。
`Profile(reasoning_effort="high")` または `load_profile(..., overrides={"reasoning_effort": "high"})` で指定できます。
未指定時に接続先の既定値を補完しません。Ollama専用の `ollama.think` はこの値へ変換しません。
`load_profile()` / `load_config().profile()` で得た `Profile.profile_name` は、設定の上書き後も保持します。
名前は設定項目には追加されず、プロファイルの `model_dump()` には含めません。
直接作成したプロファイルでは `Runtime(profile, profile_name="app-profile")` で任意の識別名を指定できます。
0.3以前の記録を `GenerationRecord` へ読み込むと、未記録の3項目は `null` です。

生成条件のハッシュには、接続先の種類、要求モデル、推論設定、タイムアウト、出力トークン上限、
`local_only`、`schema_name` と、該当するCLI実行ファイル指定／Ollama設定／Azure endpointを含めます。
キー順に依存せず、省略したCLI・Ollama設定は既定値へ展開してハッシュ化します。
プロファイル名、認証方式、環境変数名・値、テナント、トークンスコープ、認証コールバックは含めません。
参考単価も生成条件のハッシュには含めません。単価更新だけで再生成する必要はなく、計算時の単価は概算結果に保存します。
プロンプトとスキーマ本文は既存の2つのハッシュで識別します。
実行ファイルやendpointの生の値は記録に追加しません。

再生成判定には、Bridge版と3つのハッシュを併せて比較してください。
同じ値でも生成結果の一致を保証しません。CLIの自動モデル選択・実行ファイルの中身、サーバー側のモデル変更、
認証先の権限差、独自backendの内部設定は、このハッシュだけでは検出できません。

利用量が得られないフィールドは `null` であり、ゼロではありません。
JSON解析・スキーマ不一致・途中終了・拒否・本文欠落などで失敗しても、
解析できた応答にある利用量とモデル情報を失敗記録へ保持します。
CodexとClaude Codeでは、非ゼロ終了・タイムアウト時も取得済みの標準出力から読み取れる情報を保持します。
`Usage.completeness` は `complete` / `partial` / `unknown` です。
途中失敗などの `partial` では直下の総量を `null` にし、判明した数値は `known_subtotal: TokenCounts` に保持します。
`complete` でも項目単位の欠測はあり得ます。生成結果の成功・失敗とは別の判定です。
応答全体が不正なJSONの場合や、応答を取得できなかった通信失敗では情報を推測しません。
LiteLLMが補完するモデル名・推定トークン数は使用せず、接続先の元の応答にある情報だけを記録します。
`Usage.input_tokens_scope` は通常 `total`（キャッシュ分を含む）で、Claude Codeは `uncached` です。
Claudeの入力値を改変せず、コスト計算時にキャッシュ読込・書込を足して全入力を扱います。
必要なキャッシュ数が取得できなければ金額も不明です。推論tokenは出力に含まれるため再加算しません。
失敗時も総量が分かる場合は参考額を計算します。部分利用量では金額を不明とし、`usage_incomplete` を返します。
小計は項目ごとに対象範囲が異なり得るため、自動で金額へ変換しません。未取得分を事前概算で埋めません。

参考額の計算はBridge、処理全体の上限・実行可否・複数プロセス間の予算管理は利用側の担当です。
詳しい単価・欠測・キャッシュの契約は [コスト概算](costs.md) にあります。
0.4以前のClaude記録を再計算するときは、`input_tokens_scope="uncached"` を指定し、
元の記録から必要なキャッシュ数を補ってください。不明な数値を0として補完しないでください。

`Runtime(profile, observer=callback)` で完了記録を受け取れます。
入力検証に失敗した場合は生成前なので通知しません。
プロバイダー呼び出し後の成功または想定済みの失敗について1回通知します。
コールバックの例外は警告にとどめ、取得済みの成功結果を失敗へ変えません。
保存が必須のアプリは戻り値を受け取って自分で保存・検証してください。

## 例外

`GenAIError` が共通の基底クラスです。

| 型 | 主な原因 |
| --- | --- |
| `ConfigError` | 不正な設定、見つからないプロファイル、既存設定との競合 |
| `RequestError` | 不正なプロンプト／スキーマ |
| `ProviderError` | 認証、実行ファイル、タイムアウト、HTTPエラー、未完了応答 |
| `OutputValidationError` | JSONの解析やスキーマ検証の失敗 |

各例外に `code` があり、呼び出し後の失敗には `record` が付きます。
CLIの異常終了・タイムアウトでは `process_diagnostics` に `ProcessDiagnostics` が付きます。`exit_code`、`stderr`、`stderr_truncated`、`error_events`、`error_events_truncated` を持ち、本文は各末尾16,384文字までです。`error_events` はCodexのerror/turn.failedイベントだけを含みます。プロセス起動前の失敗やHTTP経由の失敗では `None` です。

診断本文は個人情報・認証情報を含み得るため、例外文字列・repr・GenerationRecord・通常ログ・補助CLIのJSONへは含めません。保存が必要な呼び出し元だけが `dataclasses.asdict(error.process_diagnostics)` を私有のローカル記録へ保存してください。Bridge自身は永続化しません。成功時のstdout全体は診断情報に残しません。

Copilotの引数エラーも `Runtime.generate()` が送出する同じ例外の
`error.process_diagnostics.stderr` から取得できます。例えば `--no-remote was removed` は
`process_exit` と終了コード1に加えてここに保持されます。テキスト・画像入力で共通です。
通常のエラーメッセージはCLI引数・認証・モデルと私有の診断情報を確認するよう案内し、stderr自体は表示しません。
この診断契約はBridge 0.10.1以降に含まれます。古いコミットを固定した利用側はBridge依存を更新し、
例外を文字列に変換して捨てる前に診断を取得してください。observerには本文を含まない記録だけが渡ります。

`ProviderError` は次の再試行判断用情報を持ち、補助CLIの `error` JSONにも含めます。

| フィールド | 契約 |
| --- | --- |
| `http_status` | 取得したHTTP状態コード。非HTTPのエラー・未取得は `None` |
| `retry_after_seconds` | `Retry-After` を秒数へ正規化した待機目安。未取得・不正値は `None` |
| `retryable` | 一時的なHTTP障害かの参考値。429 / 500 / 502 / 503 / 504で `True` |
| `submission_unknown` | 送信・課金結果が不明な場合に `True` |

`Retry-After` は秒数とHTTP日時に対応し、日時は受信処理時のUTC時刻との差に変換します。
過去の日時は0です。元のヘッダー・応答本文は記録へ追加しません。
`retry_after_seconds` が取得できても再試行可能とは限らず、`retryable` も重複課金がない保証ではありません。
自動待機・再試行は実行しません。
`submission_unknown` はプロセスや通信の失敗により送信・課金結果が不明な場合に `true` です。
再試行は利用側で重複・課金を判断し、回数を制限してください。

`local_io` はローカルのファイル操作の失敗です。
CLI接続が、CLIを起動する前のファイル操作（実行ファイルの確認、専用一時フォルダの作成、スキーマ・画像の書き込み、同梱の指示文の読み込み）に失敗した場合は、接続先へは何も送信していません。Ollamaで同梱の指示文を読めない場合も、生成の要求は送信していません（`local_only` のモデル情報の照会は、その前に行われます）。
`submission_unknown` は `false` で、再試行しても二重に課金されません。
独自アダプターなどから `OSError` がそのまま出た場合も `local_io` ですが、送信したかを判断できないため `submission_unknown` は `true` です。
回答を受け取った後、または接続先が失敗した後の専用一時フォルダの削除の失敗は、`local_io` にしません。呼び出しの結果は変えず、WARNINGログにフォルダ名を書きます。

`Profile` や `GenerationRequest` の構築時に型が誤っている場合は Pydantic の `ValidationError` です。
構築エラーを記録する際は、Pydanticのエラーに含まれる入力値をそのまま公開ログへ出さないでください。
ライブラリ内部の想定外のプログラミングエラーは握りつぶしません。
ただし、外部SDKの例外には応答本文が含まれるため、SDK境界では内容を除いた `ProviderError` に変換します。
`sdk_error` はSDK内部または未対応の要求形式、`sdk_configuration` はSDKの全体設定との競合です。
詳細な初期化方針は [接続仕様](providers.md#litellm-python-sdk) を参照してください。

## 拡張と保存

`Runtime(..., backend=...)` には `providers.base.Backend` に合うアダプターを渡せます。
この注入機能はテストや利用側が管理する接続向けです。
独自アダプターは通信制限などを自ら実装してください。
`backend=` で渡したオブジェクトと `token_provider=` は利用側の所有物であり、Runtimeは閉じません。
`LiteLLMBackend` を明示的に作成・注入する場合は利用側で `backend.close()` を実行してください。
独自アダプターは失敗時に `GenAIError.metadata = ResponseMetadata(response_model=..., usage=...)` を設定すると、
取得済み情報をRuntimeの失敗記録へ引き継げます。本文や認証情報をmetadataへ入れないでください。
公開モデル・例外はLiteLLM固有の型を要求しません。

パッケージは生成結果や実行記録を永続保存しません。
利用側の保存形式に変換する場合は、`data` と `record` を分け、生成内容の検証を済ませてから保存してください。
JSON本体だけを返す既存の関数に合わせる場合は `result.data` を返せますが、実行記録の保存は利用側で別途行います。
成功時・失敗時とも、利用量の `completeness`、`known_subtotal`、各項目の `null` と、コストの `unavailable_reason` を保持してください。
総量と小計の意味、旧記録の読み込み時の扱いは [利用量の完全性](costs.md#総量既知小計完全性) を参照してください。
保存済み記録の再利用や再生成は利用側で判断し、アプリ独自の生成条件も判定に含めます。
プロンプト本文・認証情報・応答本文をエラーメッセージに含めません。
呼び出し元が作るログ、標準出力に返す成功データ、外部CLIやSDK自身のログは別の管理対象です。
