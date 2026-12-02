# Tkn GenAI Bridge — Python CLI 共通の生成AI呼び出し

`tkn-genai-bridge` は、Python で作成した複数の CLI から、同じ API と接続設定で生成AIを呼び出すためのパッケージです。
プロンプトと JSON Schema を渡すと、検証済みの JSON オブジェクトと、モデル・利用量・実行時間の情報を返します。
6種類の接続先で画像入力に対応します。[VLM比較結果](docs/reference/vision.md)に、料理写真・Excel画面のモデル別の認識結果、誤認例、所要時間をまとめています。
生成前のtoken概算と、設定した参考単価によるコスト概算も通信なしで計算できます。

利用側の CLI は、プロンプトと期待する出力形式（JSON Schema）を用意し、接続プロファイルを指定して Bridge を呼び出します。
接続プロファイルを変えることで、同じ呼び出し方で Codex、Claude Code、GitHub Copilot、Google Antigravity（agy）、Ollama、Azure OpenAI を利用できます。
正常に生成・検証できた場合の流れは次のとおりです。

```mermaid
sequenceDiagram
    participant App as 利用側の Python CLI
    participant Bridge as Tkn GenAI Bridge
    participant AI as 選択した生成AI接続先

    App->>Bridge: プロンプト・JSON Schema を渡して生成を依頼
    Bridge->>Bridge: 接続プロファイルに応じた呼び出し方法を選択
    Bridge->>AI: 生成を要求
    AI-->>Bridge: 生成結果・取得できたモデルや利用量の情報
    Bridge->>Bridge: 結果を JSON Schema で検証し、実行情報をまとめる
    Bridge-->>App: data（検証済み JSON）と record（実行情報）
    App->>App: 結果の内容を確認し、用途に応じて整形・保存
```

初めて使う場合は「セットアップ」から「Python CLI に組み込む」まで進めてください。
既存アプリへの導入は「[既存の生成処理を置き換える](#既存の生成処理を置き換える)」、設定の全項目は [設定仕様](docs/reference/configuration.md)、バージョンごとの変更と互換性は [変更履歴](CHANGELOG.md) を参照してください。

## 担当する範囲

| Tkn GenAI Bridgeの担当範囲                           | 本パッケージを利用する側の担当範囲                     |
| ---------------------------------------------------- | ------------------------------------------------------ |
| 接続先の選択、共通設定、認証方法、通信・外部プロセス | 入力ファイルの選択、分割・統合、用途に合ったプロンプト |
| タイムアウト、例外、JSON Schema 検証、実行情報       | 出典との照合、Markdown への整形、保存・再開            |
| token概算、参考単価の設定、tokenからの金額計算       | 許容額・回数・tokenの上限、実行可否、処理全体の予算    |

以下の矢印は呼び出し関係です。
接続プロファイルはモデル・接続先・認証方法をまとめた設定で、出力内容を定義するプロンプトやスキーマとは別に管理します。
利用側アプリは、自身の設定に持つ接続プロファイルを `Profile` として渡します。Bridge の設定ファイルは、補助CLIと共有設定を選んだ場合だけ読みます。

```mermaid
flowchart LR
    A["Python CLI"] --> B["本Bridge"]
    C["接続プロファイル（Profile）"] --> B
    B --> D["CLI: Codex / Claude Code / Copilot / agy"]
    B --> E["LiteLLM Python SDK"]
    E --> G["Ollama / Azure OpenAI"]
    D --> F["JSON検証・実行情報"]
    G --> F
    F --> A
```

常駐サーバーは不要です。
接続先への呼び出しをこの Python パッケージに集約します。
Ollama と Azure OpenAI への生成要求には [LiteLLM Python SDK](https://docs.litellm.ai/docs/) を使います。
共通パッケージが設定・認証・ローカル限定の確認・出力検証・実行記録を担当し、LiteLLM が API ごとの要求形式と呼び出しを担当します。
Codex・Claude Code・GitHub Copilot・Google Antigravity は CLI アダプターで呼び出します。
LiteLLM Proxy や Docker の起動、各 CLI での LiteLLM の直接利用は不要です。

## 使い分け（エージェントCLIの直接呼び出しとの違い）

本パッケージは、**Python CLI アプリから「プロンプト＋JSON Schema → 検証済み JSON」を安定して得るための共通ライブラリ**です。AIエージェント同士の協業で使う `codex`・`claude`・`agy` などの CLI 直接呼び出しとは、次のように役割を分けます。

| 用途 | 推奨する呼び出し方 | 理由 |
| --- | --- | --- |
| 自作 Python CLI（定期バッチ・要約・抽出・VLM解析など）から構造化出力を得る | `tkn-genai-bridge`（Python ライブラリ） | 接続先の切替（CLI 4種・Ollama・Azure OpenAI）、JSON Schema 検証、例外・タイムアウト統一、token・参考コストの記録、CLI固有の副作用対策（一時フォルダ管理・auto memory 抑止など）を 1 か所に集約できる |
| AIエージェント（Antigravity・Claude Code・Codex など）から別エージェントへ自律作業を委譲する | `codex`・`claude`・`agy` CLI を直接実行 | `--worktree` での隔離、ファイルの読み書きやテスト実行、`resume` によるマルチターン継続、`codex review` などの専用サブコマンドはエージェント CLI 自体の機能を使うのが自然 |

人が単発の作業や自律実行を頼む用途には各エージェント CLI の直接利用が向いており、`tkn-genai-bridge` の補助 CLI（`tkn-genai-bridge generate` など）は接続確認や設定検証に使う位置づけです。

## セットアップ

Python 3.11 以上と [uv](https://docs.astral.sh/uv/) が必要です。
動作確認は Windows のみです。コマンドプロンプト（CMD）や Linux での実動作は未確認です。
利用する接続先の CLI または生成AIサーバーを別途導入し、認証やモデルの準備を済ませてください。

### 補助CLIをインストールする

設定管理や単独実行に使う `tkn-genai-bridge` をインストールします。
コマンドはターミナルで実行します。パスの例は Windows 形式なので、利用環境に合わせて実際のフォルダのパスに置き換えてください。

```shell
cd "C:\path\to\tkn_genai_bridge"
uv tool install .
tkn-genai-bridge --help
```

Azure OpenAI の API キー認証と Microsoft Entra ID 認証（ブラウザー認証を含む）に必要なライブラリも、このインストールに含まれます。
認証方法によってインストール手順を変える必要はありません。

これは補助CLIの専用環境へのインストールです。
自分の Python CLI から import する場合は、後述のとおり、そのプロジェクトにも依存関係を追加します。

### 設定を行う

```shell
tkn-genai-bridge config init --dry-run
tkn-genai-bridge config init
tkn-genai-bridge config list --no-project-config
```

`config init` は `~/.tkn/genai_bridge/config.yaml` を作成し、絶対パスと作成結果を表示します。
同じ内容なら `unchanged`、編集済みならエラーで停止して既存ファイルを保持します。
作成したファイルを編集し、利用する接続プロファイルを追加してください。

`config list` は設定と設定元を1行1項目の `key=value` で表示します。
Windowsパスはそのままコピーできます。JSONが必要な場合は `config list --json` を使います。

初期設定は `codex-default` です。
Codex CLI のログイン済み認証を使い、モデルは CLI の既定値を使います。
モデルを固定したい場合は、その環境で利用可能なモデル名を `model` に指定します。
共有設定の具体例は [設定仕様](docs/reference/configuration.md) を参照してください。
Google Antigravity CLI を使う場合は、事前に `agy` でログインし、`--profile antigravity-default` を指定します。
`model: null` は agy の既定モデルを使い、固定する場合は `agy models` でモデル名を確認します。

### Claude Codeでログインする

Claude Codeを使う場合は、Bridgeを実行するのと同じOSユーザーのターミナルで認証します。
claude.aiアカウントを使う場合の初回ログイン、または認証が無効になった場合の再ログインは次のコマンドです。

```shell
claude auth login --claudeai
claude auth status
```

ブラウザーでログインし、認証コードが表示された場合は、コマンドを実行したターミナルへ貼り付けてください。
認証コードやトークンをBridgeの設定ファイルに書く必要はありません。
`claude auth status` の `loggedIn: true` やCLI画面の表示だけでは、実際の生成が成功する保証にはなりません。
次節の実行例では `--profile claude-default` を指定し、サンプルで確認してください。
正常に生成できていれば、毎回ログインする必要はありません。

詳しい確認手順と失敗時の切り分けは [Claude Codeのログインと動作確認](docs/reference/providers.md#claude-codeのログインと動作確認) を参照してください。

## 最初の実行と結果確認

リポジトリ直下の匿名サンプルで、設定・入力・実行ファイルを確認します。

```shell
tkn-genai-bridge generate --no-project-config --profile codex-default --prompt-file examples/prompt.txt --schema-file examples/output.schema.json --dry-run
```

dry-run は通信、認証、生成AIの呼び出し、ファイル作成を行いません。
設定確認と dry-run では LiteLLM SDK も読み込みません。
認証状態やモデルの利用可否、サーバー側のスキーマ対応は、本実行で確認されます。
`will_call_provider=false` と終了コード `0` が入力検証成功の目印です。

**次の通常実行はプロンプトとスキーマを接続先へ送り、API料金やサービスの利用枠を消費する場合があります。**
`--dry-run` を外して実行します。

```shell
tkn-genai-bridge generate --no-project-config --profile codex-default --prompt-file examples/prompt.txt --schema-file examples/output.schema.json
```

標準出力は1行1項目の `key=value` 一覧です。`data` 配下に検証済みの結果、`record` 配下に実行情報が入ります。
例えば `record.status=succeeded` が生成成功の目印です。機械処理には `--json` を明示してください。
標準エラーには進捗と `[SUCCESS]` を表示します。
生成結果は自動保存しません。保存先と上書きの判断は呼び出し元が担当します。

再実行すると毎回新しい生成要求を送ります。
パッケージは自動再試行、別接続先への切り替え、生成結果のキャッシュを行いません。
失敗時は `error.code` を確認し、認証・設定・モデル・入力を修正してください。
HTTPエラーでは `error.http_status` と `error.retry_after_seconds` から状態コードと待機目安を取得できます。
待機・再試行の実行判断は利用側で行います。
タイムアウトや通信断では、接続先で処理が完了したか、料金が発生したか分からないことがあります。

## Python CLI に組み込む

### 利用側プロジェクトに追加する

ローカル開発では、利用側のプロジェクトで次のように追加します。

```shell
cd "C:\path\to\your_cli"
uv add "C:\path\to\tkn_genai_bridge"
uv run python -c "import tkn_genai_bridge; print(tkn_genai_bridge.__version__)"
```

これは通常のインストールです。
開発用の直接参照が必要な場合だけ `uv add --editable` を使います。
公開する利用側リポジトリには、個人環境の絶対パスを含む依存設定を残さないでください。
配布用には [uv の Git 依存](https://docs.astral.sh/uv/concepts/projects/dependencies/#git) で実際のリポジトリURLとタグ・コミットを指定するか、ビルドした wheel を使ってください。
このプロジェクトは PyPI への公開を前提としていません。

### 最小の呼び出しコード

```python
from tkn_genai_bridge import GenerationRequest, Profile, Runtime

profile = Profile(provider="codex")  # 認証済みの Codex CLI と既定モデルを使用
request = GenerationRequest(
    prompt="「火曜日に公開し、金曜日に意見を確認する」を一文で要約してください。",
    output_schema={
        "type": "object",
        "properties": {"summary": {"type": "string"}},
        "required": ["summary"],
        "additionalProperties": False,
    },
)
with Runtime(profile, profile_name="codex-default") as runtime:
    print(runtime.plan(request).model_dump())  # 通信せずに検証
    result = runtime.generate(request)  # 生成AIを呼び出す
print(result.data["summary"])
print(result.record.model_dump())
```

連続生成では同じ `Runtime` を使い、ループの外側を `with` で囲みます。
Azureの認証オブジェクトを再利用し、終了時に解放します。明示的な `runtime.close()` も使えます。
失敗時も、取得済みのモデル情報・利用量は `GenAIError.record` から確認できます。
記録と dry-run の結果には、Bridgeのバージョン、使用プロファイル名、認証情報を除く生成条件のハッシュが含まれます。

`Profile` を直接作ると、Bridge の設定ファイルは読み取りも検証もしません。
利用側アプリは Bridge の `config init` なしで動作します。
利用者が接続先を選べるようにする場合は、次の「[利用側アプリの設定に接続先を持たせる](#利用側アプリの設定に接続先を持たせる)」を参照してください。

実用のプロンプトとスキーマは利用側パッケージのリソースに置いてください。
実行できるサンプルは [examples/use_runtime.py](examples/use_runtime.py)、例外と結果の契約は [Python API](docs/reference/api.md) にあります。

### 利用側アプリの設定に接続先を持たせる

利用側アプリを単独のインストールで動作させるには、接続先・モデルをアプリ自身の設定ファイルに定義します。
検証した `Profile` を `Runtime` へ直接渡すため、共有設定 `~/.tkn/genai_bridge/config.yaml` と CWD 設定は読みません。
利用者は Bridge の設定ファイルを作る必要がなく、アプリの設定だけで接続先を確認・変更できます。
tkn 系の利用側アプリは、設定ファイルのトップレベル `genai_profiles` に接続先を定義し、生成の設定の `genai_profile` で名前を選びます。

```yaml
# 利用側アプリの config.yaml の例
genai_profiles:
  codex-default:
    provider: codex
    model: null
  claude-default:
    provider: claude-code
    model: null
generation:
  genai_profile: codex-default
```

```python
from typing import Any

from tkn_genai_bridge import Profile, Runtime


def resolve_profile(app_config: dict[str, Any]) -> tuple[str, Profile]:
    name = app_config["generation"]["genai_profile"]
    try:
        settings = app_config["genai_profiles"][name]
    except KeyError:
        raise ValueError(f"GenAI profile is not defined in genai_profiles: {name}") from None
    return name, Profile.model_validate(settings)


name, profile = resolve_profile(app_config)
with Runtime(profile, profile_name=name) as runtime:
    plan = runtime.plan(request)
```

- 各接続先の項目は、[設定仕様](docs/reference/configuration.md) の `profiles.<name>` 以下と同じです。`Profile.model_validate()` は未知の項目、型の誤り、接続先と矛盾する組み合わせを拒否します。
- 組み込みの接続先（`codex-default` など）はアプリ側の既定値として定義します。未定義の名前はエラーにし、共有設定や別の接続先へフォールバックしないでください。
- `profile_name` を渡すと、dry-run の結果と実行記録に接続先の名前が残ります。
- `cli.executable` の相対パスは、その値を書いた設定ファイルのフォルダを基準に解決してから渡すと、実行時 CWD に依存しません。`codex` のようなコマンド名は PATH から探します。
- 秘密値は設定ファイルに書かず、認証済み CLI や `azure.api_key_env` などの環境変数名を使います。
- その回だけの変更は、検証前の設定に上書きしてから `Profile.model_validate()` に渡します。

### Bridge の設定ファイルを使う

Bridge の設定スキーマのファイルを読み込む場合は `load_config()` / `load_profile()` を使います。
既定ではユーザー共通の共有設定を読むため、共有設定に依存してよい用途に限ります。
利用側アプリで Bridge の依存バージョンと設定を一緒に管理する場合は、
`config_file` に専用ファイルを渡し、`include_user=False` を明示します。
`load_config()` と `load_profile()` の両方に対応しています。

```python
from pathlib import Path
from tkn_genai_bridge import load_config, load_profile

# 従来どおりユーザー共通設定を使用（CWD 設定は読まない）
shared = load_profile("codex-default")

# ファイルから読むのはアプリ専用設定だけ
app_config = Path("C:/path/to/your_cli/bridge.yaml")
resolved = load_config(config_file=app_config, include_user=False)
profile = load_profile(config_file=app_config, include_user=False)
```

専用ファイルにも [Bridge の設定スキーマ](docs/reference/configuration.md) を使います。
利用側アプリ独自の設定キーを混在させず、アプリが管理する絶対パスを渡すと実行時 CWD に依存しません。
組み込み既定値と明示的な `overrides` は適用されます。
共有設定と CWD 設定は読み取りも検証もせず、それらにしかないプロファイルは参照できません。
専用ファイルが存在しない・不正な場合はエラーになり、共有設定へフォールバックしません。
`config_file` だけを指定した場合は、従来どおり共有設定に追加マージします。

CLI は既定で CWD 設定も読むため、専用設定だけを使う場合は両方の省略オプションを付けます。
以下はいずれも生成 API を呼び出さない確認です。

```shell
# ユーザー共通設定を使用（CWD 設定は省略）
tkn-genai-bridge config list --no-project-config

# アプリ専用設定だけを使用
tkn-genai-bridge config list --config "C:/path/to/your_cli/bridge.yaml" --no-user-config --no-project-config --json
tkn-genai-bridge generate --config "C:/path/to/your_cli/bridge.yaml" --no-user-config --no-project-config --prompt-file examples/prompt.txt --schema-file examples/output.schema.json --dry-run
```

### Effort level（推論設定）を指定する

CLIでは `--reasoning-effort`、Pythonではプロファイルの `reasoning_effort` に指定します。
以下は `high` を指定する例です。接続先とモデルが対応する値を使ってください。

```shell
tkn-genai-bridge generate --profile codex-default --reasoning-effort high --prompt-file examples/prompt.txt --schema-file examples/output.schema.json --json
```

```python
profile = Profile(provider="codex", reasoning_effort="high")
with Runtime(profile, profile_name="codex-high") as runtime:
    plan = runtime.plan(request)
    result = runtime.generate(request)
print(plan.reasoning_effort)           # high
print(result.record.reasoning_effort)  # high
```

利用側アプリの接続設定（例: `genai_profiles.<name>.reasoning_effort`）や、補助CLIの共有設定 `profiles.<name>.reasoning_effort` で継続的に指定することもできます。
CLIのオプション・`load_profile()` の `overrides` は、その呼び出しだけ設定を上書きします。
成功・生成失敗の実行記録とdry-run結果には、要求したEffort levelを `reasoning_effort` として返します。
未指定は `null` で、接続先が実際に採用した値を推測・確認するものではありません。
Ollamaは `reasoning_effort` に対応せず、専用の `ollama.think` を使います。

### 画像を添付する

Python APIでは `GenerationRequest.images` に `ImageInput.from_file()` で読み込んだ画像を渡します。
補助CLIでは `--image` を繰り返して指定します。次の例は通信しない事前確認です。

```shell
tkn-genai-bridge generate --no-project-config --profile codex-default --prompt-file examples/vision-prompt.txt --schema-file examples/vision-output.schema.json --image overview.png --image detail.png --dry-run
```

画像の渡し方・対応範囲・ローカル限定の `local-vision` は[接続仕様](docs/reference/providers.md#画像入力の対応範囲と使い方)、モデル別の認識結果と使い分けは[VLM比較レポート](docs/reference/vision.md)を参照してください。

### 既存の生成処理を置き換える

既存アプリに導入する開発者は、接続先への呼び出し部分を `Runtime` に置き換えます。
入力の加工、内容・出典の検証、予算管理、保存・再開は利用側に保持します。

1. 利用側の依存関係に Bridge を追加し、使用するバージョンを固定します。
2. 接続先・モデルを利用側アプリの設定（例: `genai_profiles`）に定義し、`Profile` として検証して `Runtime` へ渡します。Bridge の共有設定に依存しないため、利用側アプリだけをインストールすれば動作します。詳しくは「[利用側アプリの設定に接続先を持たせる](#利用側アプリの設定に接続先を持たせる)」を参照してください。
3. 生成前の確認には `plan()`、本実行には `generate()` を使います。dry-run では `plan()` までにとどめ、本実行の直前に利用側の予算・回数上限を確認します。
4. `result.data` の内容を元データと照合してから、既存の保存処理へ渡します。`result.record` と失敗時の `GenAIError.record` は、利用側の記録形式に合わせて保存します。
5. 匿名の入力・応答で、生成結果、失敗、利用量の記録、再開動作を確認します。実サービスでの確認は送信可能な入力と費用を確認してから行い、利用側CLIを再インストールします。

戻り値・失敗記録・再生成判定の詳細は [Python API](docs/reference/api.md)、予算確認に使う値は [token・コスト概算](docs/reference/costs.md) を参照してください。

## token・コストを確認する

`runtime.plan(request)` は `token_estimate` と `cost_estimate` を返します。
入力tokenは、プロンプト・スキーマなどのUTF-8バイト数に余裕分を加えた粗い概算です。
出力tokenは `max_output_tokens`、または `plan(request, output_tokens=1000)` の仮定値を使います。
実際の使用量や料金の上限を保証する値ではありません。
独自tokenizerや既存CLIの推定は、`plan(request, input_tokens=4200, input_tokens_method="local-tokenizer-v1")`
で渡せます。Bridgeは余裕分を追加せず、指定値と推定方法を計画に残します。

参考単価は、共有設定の `profiles.<name>.pricing.<model>` に通貨・基準日・100万tokenあたりの価格を設定します。
Azureではモデル名の代わりにデプロイ名をキーにします。単価の取得・更新や為替換算は行いません。
設定例と詳しい計算方法は [コスト概算](docs/reference/costs.md) を参照してください。

生成後は `result.record.usage` に取得できたtoken数、`result.record.cost_estimate` に参考額が入ります。
`usage.completeness` で全体が判明したかを区別し、途中失敗で判明した分は `usage.known_subtotal` に残します。
部分利用量の総量・全額は不明として扱います。
料金を更新しても保存済みのtoken数から `estimate_cost(usage, pricing)` で再計算できます。
金額を計算できない場合は `amount: null` と理由を返します。未設定を無料とは扱いません。
実行するか、上限超過で止めるかは利用側CLIが決めます。

補助CLIの `generate --dry-run` でも同じ情報を表示します。
`--estimate-output-tokens 1000` を追加すると、生成設定を変えずに出力tokenの仮定値を指定できます。

## コマンド一覧

共通の `--json` / `--quiet` / `--verbose` はコマンドの前後に指定できます。
`config --json list` のような多段サブコマンド間の指定も有効です。
`--quiet` と `--verbose` は同時には使えません。ログ量だけを制御し、最終結果は常に表示します。
各コマンドの設定オプションはコマンドの後に指定します。

| 目的                 | コマンド                                                            | 結果・副作用                           |
| -------------------- | ------------------------------------------------------------------- | -------------------------------------- |
| 設定の作成           | `tkn-genai-bridge config init [--path PATH] [--dry-run]`          | 通常は設定ファイルを新規作成           |
| 設定元と最終値の確認 | `tkn-genai-bridge config list [--config PATH] [--profile NAME] [--json]`   | 読み取りのみ。認証情報の値は解決しない |
| 生成                 | `tkn-genai-bridge generate --prompt-file PATH --schema-file PATH` | 接続先へ送信し、結果と実行情報を表示            |
| 生成前の確認         | 上記に`--dry-run` を追加                                          | 通信・認証・書き込みなし               |
| バージョン確認       | `tkn-genai-bridge --version`                                      | インストール済みの版を表示             |

dry-run専用の `--estimate-input-tokens` / `--estimate-output-tokens` は0以上の整数です。
`--estimate-input-method` は入力推定値と併用し、その推定方法名を記録できます。
設定確認と生成には `--profile`、`--model`、`--reasoning-effort`、`--timeout-seconds`、`--no-user-config`、`--no-project-config` も使えます。
正常終了は `0`、生成・実行失敗は `1`、引数・設定・入力モデル検証エラーは `2`、中断は `130` です。
スキーマファイルのJSON不正など、`RequestError` に該当する要求エラーは `1` です。

### 結果を機械処理に渡す

`generate`、`generate --dry-run`、`config init`、`config list` とエラー時の結果は、既定で `key=value` 一覧です。
機械処理用のJSONは `--json` で選びます。パイプやリダイレクトで形式が変わることはありません。

```shell
tkn-genai-bridge config init --dry-run --json
tkn-genai-bridge --json generate --no-project-config --prompt-file examples/prompt.txt --schema-file examples/output.schema.json --dry-run
```

Pythonから結果を解析する場合も、`--json` を明示し、終了コードを確認します。
次の例はリポジトリ直下で実行し、生成AIを呼び出さずに計画を取得します。

```python
import json
import subprocess

completed = subprocess.run(
    ["tkn-genai-bridge", "--json", "generate", "--no-project-config",
     "--prompt-file", "examples/prompt.txt", "--schema-file", "examples/output.schema.json",
     "--dry-run"],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
result = json.loads(completed.stdout)
if completed.returncode:
    raise RuntimeError(result["error"]["code"])
assert result["will_call_provider"] is False
```

通常表示もJSONも全項目を返し、省略・切り詰めは行いません。`--full-output` は設けていません。
出力のキー・型、エラー対象パス、終了コードは [CLI出力仕様](docs/reference/cli-output.md) を参照してください。

## 対応範囲と注意点

| 接続先             | 方式                                 | 事前に用意するもの                                 |
| ------------------ | ------------------------------------ | -------------------------------------------------- |
| Codex              | `codex exec`                       | 対応オプションを持つスタンドアロンCLIとログイン    |
| Claude Code        | `claude -p`                        | CLIと[ログイン済み認証](#claude-codeでログインする) |
| GitHub Copilot     | 標準入力。画像ありはJSONL出力       | CLIと認証                                          |
| Google Antigravity | `agy` のNDJSON入出力               | CLIとログイン済み認証                              |
| Ollama             | LiteLLM SDK → ローカル`/api/chat` | サーバーと取得済みモデル                           |
| Azure OpenAI       | LiteLLM SDK → v1 Chat Completions   | endpoint、デプロイ名、APIキーまたはEntra認証       |

JSON Schema は Draft 2020-12 のオブジェクトを受け付け、生成後に元のスキーマで検証します。
接続先が対応するスキーマの範囲は異なります。
このパッケージは制約を自動で削除しません。
LiteLLM への切り替えで、設定の `provider` や `model` に接頭辞を追加する必要はありません。
本パッケージが公開する接続先は上記の6種類です。LiteLLM の全プロバイダーを直接指定する設定は提供しません。
構造が正しくても内容の正しさや出典との一致は利用側で検証してください。

`local_only: true` は Ollama だけに許可し、ループバック接続、プロキシ無効化、リダイレクト拒否、モデル情報の確認を行います。
Ollama 側でもクラウド機能を無効化して使ってください。
[Ollama公式の設定方法](https://docs.ollama.com/faq#how-do-i-disable-ollama-cloud-features) を参照してください。
ローカルサーバー自体の通信を、このパッケージだけで遮断することはできません。

CLI接続は専用の一時フォルダで実行し、終了時にパッケージの一時ファイルを削除します。
外部CLI自身の認証情報、ログ、キャッシュは各製品が管理します。
エージェント製品の完全な隔離環境を提供するものではありません。

自動テストでは通信・外部CLIを置き換え、6種類の要求形式とエラー処理を確認します。
API接続は実際の LiteLLM SDK と匿名の応答を使い、外部通信を拒否したプロセスでも確認します。
2026-09-25にWindowsで全6種類の認証・サンプル生成・JSON検証を確認しました。詳細は [接続仕様](docs/reference/providers.md#cli接続) を参照してください。
実請求額との照合、用途ごとの出力品質と Linux の実動作は未検証です。
外部CLIのオプション変更による影響は [接続仕様](docs/reference/providers.md) を参照してください。

LiteLLM は API 生成時に遅延読み込みします。初回の読み込み時間と追加の依存パッケージが必要です。
SDK の価格表・トークナイザーは同梱データを使い、SDKログ・外部コールバック・自動切り替えを使わない設定で動作します。
この初期化にはプロセス全体へ適用される設定があるため、利用側で LiteLLM を別途初期化せず、このパッケージに任せてください。
詳細は [LiteLLM の利用範囲](docs/reference/providers.md#litellm-python-sdk) を参照してください。

## 更新・開発・検証

補助CLIを更新する場合は、更新済みリポジトリで再インストールします。

```shell
cd "C:\path\to\tkn_genai_bridge"
uv tool install . --reinstall
tkn-genai-bridge --version
```

各アプリケーションは別々の環境に依存パッケージを持つため、共通パッケージを編集しただけでは更新されません。
利用側で依存バージョンを更新してロックファイルを確認し、利用側CLIも再インストールしてください。
更新前に [変更履歴](CHANGELOG.md) の対象バージョンを読み、設定・保存済み記録・読み取り処理への影響を確認してください。

開発環境の作成と確認は次の手順です。

```shell
cd "C:\path\to\tkn_genai_bridge"
uv sync --locked
uv run pytest
uv run ruff check .
uv run mypy src
uv build
```

> **VS Code で開発する場合**：ターミナルで `.venv` が自動有効化されることがありますが、`uv run` の利用に有効化は不要です。
> 有効化中は開発用 CLI が優先されるため、`uv tool install . --reinstall` で更新した CLI の動作確認は、`deactivate` で解除してから行ってください。

ソースは `src/tkn_genai_bridge/`、テストは `tests/`、配布する設定と指示文は `src/tkn_genai_bridge/resources/` にあります。
テストはフレームワークが管理する一時領域を使い、実際の共有設定を変更しません。

## 関連資料

- [設定仕様と接続プロファイル例](docs/reference/configuration.md)
- [CLI出力・終了コード](docs/reference/cli-output.md)
- [Python API・失敗時の扱い](docs/reference/api.md)
- [VLM比較レポート・モデルの使い分け](docs/reference/vision.md)
- [token・コスト概算と単価設定](docs/reference/costs.md)
- [プロバイダーごとの接続仕様と公式資料](docs/reference/providers.md)
- [変更履歴](CHANGELOG.md)
- [MIT License](LICENSE)

日本語 README を主文書としています。
設計では「生成AIスクリプト開発基本方針」と「CLIリポジトリREADME執筆ガイドライン」を参照し、共通ライブラリと補助CLIの役割に合わせて適用しています。
