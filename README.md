# PrepFox

AWS 認定ソリューションアーキテクト – プロフェッショナル（SAP-C03）の AI 学習支援ツールです。AWS 公式試験シミュレーターではありません。

## Ubuntu での初回起動

Python 3.11 以上（venv を含む）、Git、認証済みの Tailscale が必要です。Tailscale の HTTPS 証明書を有効にしてください。ChatGPT を使う場合は Codex CLI も必要です。

```bash
mkdir -p ~/yamada_arcana
cd ~/yamada_arcana
git clone https://github.com/yamadaarcana/PrepFox.git
cd PrepFox
bash run.sh 8504 8444
```

スクリプトは仮想環境を作成し、依存関係を導入・更新します。Streamlit を 127.0.0.1:8504 で起動し、正常性を確認した後、HTTPS 8444 番ポートで Tailscale Serve を有効にして URL を表示します。既存のルートは上書きせず、Funnel は使用しません。ポートが競合する場合は別の番号を指定してください。アプリ独自の利用者認証はないため、信頼できる端末のみにアクセスを許可してください。

ローカルのみで起動する場合：`PREPFOX_LOCAL_ONLY=1 bash run.sh 8504`。

## 更新と再起動

起動中の PrepFox を Ctrl+C で停止してから、次のコマンドを実行します。

```bash
cd ~/yamada_arcana/PrepFox
git pull --ff-only origin main
bash run.sh 8504 8444
```

Tailscale のルートは Streamlit 停止後も維持されます。不要になった場合は、8444 番ポートが PrepFox 専用であることを確認してから `sudo tailscale serve --https=8444 off` を実行してください。他のルートは削除しないでください。

## v0.7.0 の機能

- 日本語の学習画面、ダークテーマ、スクロール時も固定されるリンク式ナビゲーション。ロゴから学習トップへ戻れます。
- 小型の統計パネル（問題数・回答数・平均点、下段に学習済みスキルのカバレッジバー）と番号と正式な学習項目名を表示するパンくずリンクによる分野・タスク・スキルの移動。公式試験ガイドはページ下部に配置。
- AWS 公開サンプル問題の構成を参考にした独自の実務シナリオ型の問題文。初級150～270、中級250～420、上級350～600文字程度を目安とし、極端に短い問題や長い問題は保存しません。既存の記述式と AI 採点は維持します。
- 5 分野、21 タスク、115 スキルの階層と AWS 公式試験ガイドに基づく日本語の要約・出典リンク。
- 設定で初級・中級・上級を選択。初期値は中級で、新規問題の生成条件に反映します。
- 学習画面で新規問題を生成し、履歴タブのドロップダウンで選択すると同じページ内に問題の詳細を表示し、タイトルリンクをクリックした時だけ対象スキルへ移動します。スキル画面では問題ごとのパネル内に問題本文、回答入力欄、回答履歴、採点結果をまとめて表示します。ブックマークも対象スキルへ直接移動します。旧 /answer リンクはスキル画面へ転送します。問題の難易度は生成時に記録します。問題番号はスキルごとに1から採番し、旧データは保存順で番号を追加します。既存の内部ID、ブックマーク、回答は変更しません。
- 問題生成中は停止ボタンでローカルの生成処理を終了できます。キャンセル済み・未完了の問題は保存しません。外部 AI サービスに送信済みのリクエストは、停止後も処理・課金される可能性があります。
- 問題生成と採点の AI モデルを独立して選択（ChatGPT / Codex CLI、NanoGPT）。
- 記述式解答の採点（技術的正確性40点、網羅性30点、設計根拠20点、用語10点）。合計点は検証済みの4項目から算出します。
- 色付き／グレーのブックマークアイコン、解答履歴、YYYY/MM/DD HH:mm（日本標準時）の日時、過去の解答の折りたたみ表示。
- 平均点は範囲内の全回答の採点結果（100点満点）の算術平均です。学習済みスキルは1回以上の採点済み回答があるスキル数です。AWS 公式試験の得点ではありません。

既存の学習データは保持します。旧バージョンの標準サンプル問題は、内容が未変更で解答履歴がない場合のみ新しいシナリオ型へ更新されます。過去に生成した問題や解答・講評は原文のままです。

Python 3.10 の旧仮想環境を使用していた場合は、Python 3.11 以上をインストールしてから、停止中に `.venv` を別名に移動し再起動してください。学習データの `.prepfox` は削除しないでください。

## AI 接続

ChatGPT は `codex login` で認証した Codex CLI を使用します。承認不要の読み取り専用サンドボックスで選択モデルを呼び出します。OpenAI API キーは不要です。
NanoGPT のキーは設定画面にセッション限定で入力するか、環境変数で設定してください。

```bash
read -rsp "NanoGPT API key: " NANOGPT_API_KEY
echo
export NANOGPT_API_KEY
bash run.sh
```

モデル一覧を更新できますが、表示モデルの利用可否はアカウントの権限や利用枠に依存します。問題生成や採点の際は選択したプロバイダーへプロンプトと解答を送信し、利用枠やクレジットを消費する場合があります。認証情報は学習データに保存されません。
接続方式は [Story Discovery Multiple Models](https://github.com/yamadaarcana/story_discovery_multiplemodel) を参考にしています。

## データベース不要の保存方式

学習データと設定は次の JSON テキストファイルに保存します。

```text
.prepfox/study.json
```

書き込みはファイルロックとアトミック更新で保護します。設定画面からデータをエクスポートできます。バックアップの作成・復元はアプリを停止して実行してください。保存先は PREPFOX_DATA_DIR で変更できます。標準の保存先は Git の追跡対象外です。学習データや認証情報を公開リポジトリへ送信しないでください。学習データの GitHub 同期は専用の非公開保存先を設定するまで未実装です。

## テスト

```bash
.venv/bin/python -m unittest discover -s tests -v
```

テストでは仮の AI 応答を使用し、有料 API を呼び出しません。実際の AI 接続と Tailscale は Ubuntu サーバーで確認してください。

## 出典

[AWS 公式 SAP-C03 試験ガイド](https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-professional-03/solutions-architect-professional-03.html)。[AWS 公開サンプル問題（SAP-C02、形式の参考のみ）](https://d1.awsstatic.com/training-and-certification/docs-sa-pro/AWS-Certified-Solutions-Architect-Professional_Sample-Questions.pdf)。学習範囲は SAP-C03 の公式基準を独自に要約しており、正確な原文はリンク先をご確認ください。AI の説明には誤りが含まれる可能性があるため、サービス仕様は公式資料で確認してください。
