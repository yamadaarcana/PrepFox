# PrepFox

## EIKEN Grade 1

On the `development` branch, choose **EIKEN Grade 1** in the header or open the [exam overview](http://127.0.0.1:8504/?exam=eiken). PrepFox remembers your header selection in a browser cookie for one year. Switching back to AWS updates the default. Direct exam links open the requested exam without changing your preference.

The overview shows both stages, timings, item counts on the full exam and response formats. Choose a skill area, then a task, or open a task directly. Use the breadcrumbs to return to the task list.

Every format includes an original practice set that works without an AI account. A set covers one text, recording, writing prompt or speaking activity. The two reading passage lengths have separate links.

| Skill area | Practice |
| --- | --- |
| Reading | Complete a sentence, fill three gaps, or answer three or four passage questions. Each item has four choices and an explanation. |
| Writing | Summarize an article in 90–110 words or support an opinion with three reasons in a 200–240 word essay. |
| Listening | Listen to a conversation, talk, real-life announcement or interview. For real-life listening, read the situation and question first. |
| Speaking | Try a one-minute conversation, choose one of five speech topics, prepare for one minute, speak for two and practice a four-minute discussion. |

Reading and listening answers are checked against the saved key. The player uses browser speech synthesis. On Linux x86-64 and ARM64, **Use server audio** switches to an offline eSpeak NG reader. A transcript is available for every listening set. Browser voice availability and quality vary by device.

In **Gap fill**, **Passage Q&A** and **Extended passage Q&A**, the answer choices appear below the passage. Select one of four options per item. Use the single optional study box to ask about the entire passage or specific numbered items. **Sentence completion** also has one optional box. Leave it blank to practice offline.

Each **Sentence completion** result starts with the correct word or phrase and its American English pronunciation in the International Phonetic Alphabet (IPA), such as **allay** /əˈleɪ/. **Listen** plays the answer using your browser’s English voice. New exercises include the IPA in the answer key. For older exercises, PrepFox can estimate it with the offline eSpeak NG reader when installed. Written IPA and synthesized speech can differ, especially for words with multiple pronunciations.

PrepFox saves the score first. If you enter a study question, the review model receives the text, questions, options, your selections, answer key and explanations together. Its reply appears with your attempt and cannot change the score. **Check again** starts a new attempt below the latest result. **Retry explanation** keeps the original attempt and score. Previously saved per-item explanations remain in your history.

Speaking is self-reviewed. Recording requires microphone permission and HTTPS or localhost. Recordings can be replayed in the session. **Log speaking practice** saves the topic and optional notes without an audio file or a numeric grade.

**Generate prompt** creates one to five new exercises for the selected task. All saved exercises for that task appear together, newest first. Opening a question from **History** or **Bookmarks** brings it to the top. A writing draft at the top stays there when generation finishes. Drafts stay with their prompts during the current session. Save a copy before refreshing the browser or stopping the server. The live counter treats contractions and hyphenated words as single words.

Choose the generation and review models in **Settings**. **Review my writing** sends your answer and prompt to the selected provider. AI requests can use credits and malformed replies may trigger one retry. You can request feedback outside the target length. Each review includes a model response and four practice scores for content, organization, vocabulary and grammar. Each category is worth up to 8 points. The total out of 32 is an unofficial practice measure and does not predict a CSE score or exam result.

Existing writing records and deep links remain valid. The first launch adds the new sample sets once. EIKEN stores prompts, attempts, saved reviews, bookmarks and model choices in `.prepfox/eiken-grade1.json` and diagnostics in `.prepfox/eiken-grade1-ai.jsonl`. Both files respect `PREPFOX_DATA_DIR`. AWS continues using `study.json` and `ai.jsonl` without migration. Keep the data directory out of the PrepFox source repository.

See the [EIKEN Grade 1 test format](https://www.eiken.or.jp/eiken/en/grades/grade_1/), [exam materials](https://www.eiken.or.jp/eiken/exam/grade_1/index.html) and [writing criteria](https://www.eiken.or.jp/eiken/exam/2016scoring_w_info.html).

### Run the development branch

Stop the running server with Ctrl+C. In an existing checkout, run the following commands.

```bash
cd ~/yamada_arcana/PrepFox
git fetch origin
git switch development
git pull --ff-only origin development
bash run.sh 8504
```

The script uses the configured Tailscale account and defaults to HTTPS port 8500. For local practice only, use `PREPFOX_LOCAL_ONLY=1 bash run.sh 8504` instead. For an existing private route on a different HTTPS port, supply that port as the second argument.

## Private GitHub backups on Ubuntu

This installation uses [yamadaarcana/PrepFox-Data](https://github.com/yamadaarcana/PrepFox-Data), a separate private repository. The backup program verifies its name, numeric GitHub ID and private visibility. It writes only to the `backups` branch. No application Git settings, staged source files or other branches are involved. Keep this repository private and limit access to people you trust. Anyone with read access can read your answers and older versions.

### Enable once on the computer with your practice data

Use the same Linux account and `PREPFOX_DATA_DIR` as the app. Install Git, Python 3.11 or later and GitHub CLI (`gh`). If necessary, run `sudo apt install gh`. Authenticate with an account that can read and write the private repository. Do not put a token in this checkout.

```bash
cd ~/yamada_arcana/PrepFox
gh auth status --hostname github.com || gh auth login --hostname github.com --git-protocol https --web
python3 backup.py enable
python3 backup.py status
```

**Verify the first backup.** Enable immediately saves existing practice files. Look for a confirmed commit and the expected filenames in the output. If there are no practice files yet, the program waits until PrepFox creates one. After enabling, start PrepFox with `bash run.sh 8504 8500`. The worker checks at startup, every five minutes and after a normal Ctrl+C shutdown. It commits only changed content. Running Streamlit directly bypasses the worker. `PREPFOX_LOCAL_ONLY=1` turns off Tailscale, but leaves enabled backups running.

- `study.json` and `eiken-grade1.json` include generated questions, saved answers, scores, reviews, bookmarks and model choices. A file appears only after you have used that exam.
- Logs, environment files, authentication settings, unsent drafts, browser preferences, recordings and local backup state are excluded. Avoid putting passwords or keys in free text. The program checks for common credential patterns but cannot recognize every secret.
- A sudden failure can lose work since the last successful check. Check **Settings → Private GitHub backup** or run `python3 backup.py status`. If a check fails, your local practice continues and the running worker retries at the next interval. Fix access errors promptly.
- Run `python3 backup.py now` to save immediately or `python3 backup.py disable` to stop future uploads. Disabling or deleting a question does not erase earlier Git history.
- Use one active computer per data repository. If the remote branch has unexpected changes, the program stops the upload. Keep both copies and compare them in separate directories. There is no automatic merge or force push.

### Restore on a replacement computer

Install Git, GitHub CLI and Python 3.11 or later. Authenticate as above. **Restore before launching PrepFox** so the app has not yet created sample files. Use a fresh checkout and an empty practice directory.

```bash
mkdir -p ~/yamada_arcana
cd ~/yamada_arcana
gh repo clone yamadaarcana/PrepFox PrepFox -- --branch development
cd PrepFox
python3 backup.py restore && python3 backup.py status
```

Restore retrieves the latest verified snapshot, checks the files and enables future backups in that directory. Check the filenames and commit, then start `bash run.sh 8504 8500`. If the destination already contains either study file, restore refuses to overwrite it. To inspect a backup separately while keeping your current files, run:

```bash
recovered="$(mktemp -d "$HOME/prepfox-recovered.XXXXXX")" &&
  PREPFOX_DATA_DIR="$recovered" python3 backup.py restore &&
  echo "$recovered"
```

## AWS SAP-C03

AWS 認定ソリューションアーキテクト – プロフェッショナル（SAP-C03）の AI 学習支援ツールです。AWS 公式試験シミュレーターではありません。

## Ubuntu での初回起動

Python 3.11 以上（venv を含む）、Git、認証済みの Tailscale が必要です。Tailscale の HTTPS 証明書を有効にしてください。ChatGPT を使う場合は Codex CLI も必要です。

```bash
mkdir -p ~/yamada_arcana
cd ~/yamada_arcana
git clone --branch development https://github.com/yamadaarcana/PrepFox.git
cd PrepFox
bash run.sh 8504 8444
```

スクリプトは仮想環境を作成し、依存関係を導入・更新します。Streamlit を 127.0.0.1:8504 で起動し、正常性を確認した後、HTTPS 8444 番ポートで Tailscale Serve を有効にして URL を表示します。既存のルートは上書きせず、Funnel は使用しません。ポートが競合する場合は別の番号を指定してください。アプリ独自の利用者認証はないため、信頼できる端末のみにアクセスを許可してください。

ローカルのみで起動する場合：`PREPFOX_LOCAL_ONLY=1 bash run.sh 8504`。

## 更新と再起動

起動中の PrepFox を Ctrl+C で停止してから、次のコマンドを実行します。

```bash
cd ~/yamada_arcana/PrepFox
git fetch origin
git switch development
git pull --ff-only origin development
bash run.sh 8504 8444
```

Tailscale のルートは Streamlit 停止後も維持されます。不要になった場合は、8444 番ポートが PrepFox 専用であることを確認してから `sudo tailscale serve --https=8444 off` を実行してください。他のルートは削除しないでください。

## v0.9.3 の機能

- 読みやすい日本語フォントスタック、余白と配色を統一したダークテーマ、アイコン付きのリンク式メニュー。
- 日本語の学習画面、ダークテーマ、スクロール時も固定されるリンク式ナビゲーション。ロゴから学習トップへ戻れます。
- 小型の統計パネル（問題数・回答数・平均点、学習トップ・分野・タスク画面の下段に学習済みスキルのカバレッジバー）と番号と正式な学習項目名を表示するパンくずリンクによる分野・タスク・スキルの移動。公式試験ガイドはページ下部に配置。
- AWS 公開サンプル問題の構成を参考にした独自の実務シナリオ型の問題文。初級150～270、中級250～420、上級350～600文字程度を目安とし、極端に短い問題や長い問題は保存しません。既存の記述式と AI 採点は維持します。
- 5 分野、21 タスク、115 スキルの階層と AWS 公式試験ガイドに基づく日本語の要約・出典リンク。
- 設定で初級・中級・上級を選択。初期値は中級で、新規問題の生成条件に反映します。
- 学習画面で新規問題を生成し、履歴タブは1ページ20件の4列テーブル（回答日時・スキル・問題#・問題文）を表示し、各問題文のリンクから対象スキルの問題へ直接移動します。回答日時は最新の保存済み回答の日時（JST）で、未回答は「—」と表示します。回答日時の新しい順、未回答は生成日時の新しい順で表示します。スキル画面では問題ごとのパネル内に問題本文、回答入力欄、回答履歴、採点結果をまとめて表示します。ブックマークも同じ4列テーブルで対象スキルへ直接移動します。旧 /answer リンクはスキル画面へ転送します。問題の難易度は生成時に記録します。問題番号はスキルごとに1から採番し、旧データは保存順で番号を追加します。既存の内部ID、ブックマーク、回答は変更しません。
- 問題生成中は停止ボタンでローカルの生成処理を終了できます。キャンセル済み・未完了の問題は保存しません。外部 AI サービスに送信済みのリクエストは、停止後も処理・課金される可能性があります。
- 問題生成と採点の AI モデルを独立して選択（ChatGPT / Codex CLI、NanoGPT）。
- AI 応答の JSON 形式を強化し、Codex CLI では出力スキーマを指定。余分な Markdown や前後の説明を取り除き、形式・採点項目が無効な場合は最大1回自動で再試行します（AI の利用枠やクレジットを追加消費する場合があります）。採点結果が保存されると該当問題の解答入力欄を空にします。採点・保存が失敗した場合は入力内容を保持し、再送信できます。
- 活動履歴タブで月別カレンダーに日ごとの保存済み回答数（JST）を表示し、前月・翌月へ移動できます。同じ問題への複数回の回答も各1件として数えます。削除した回答は集計対象から除きます。
- Logs タブで問題生成・採点の開始、成功、失敗、再試行、モデル、問題 ID、エラーコードや診断情報を確認・絞り込み・エクスポートできます。
- 記述式解答の採点（技術的正確性40点、網羅性30点、設計根拠20点、用語10点）。合計点は検証済みの4項目から算出します。
- 問題パネルの「削除」で確認後にその問題、全回答・採点結果、ブックマークを削除します。削除した問題番号は再利用しません。
- 塗りつぶし／輪郭のみのブックマークアイコン、解答履歴、YYYY/MM/DD HH:mm（日本標準時）の日時、過去の解答の折りたたみ表示。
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
.prepfox/ai.jsonl
```

学習データの書き込みはファイルロックとアトミック更新で保護します。AI ログはファイルロックで保護し、最大1000件・1 MBまで新しい記録を保持します。プロンプト、解答、AI 応答本文、API キー、CLI の生ログは記録しません。設定画面からデータをエクスポートできます。バックアップの作成・復元はアプリを停止して実行してください。保存先は PREPFOX_DATA_DIR で変更できます。標準の保存先は Git の追跡対象外です。学習データや認証情報を公開リポジトリへ送信しないでください。

## テスト

```bash
.venv/bin/python -m unittest discover -s tests -v
```

テストでは仮の AI 応答を使用し、有料 API を呼び出しません。実際の AI 接続と Tailscale は Ubuntu サーバーで確認してください。

## 出典

[AWS 公式 SAP-C03 試験ガイド](https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-professional-03/solutions-architect-professional-03.html)。[AWS 公開サンプル問題（SAP-C02、形式の参考のみ）](https://d1.awsstatic.com/training-and-certification/docs-sa-pro/AWS-Certified-Solutions-Architect-Professional_Sample-Questions.pdf)。学習範囲は SAP-C03 の公式基準を独自に要約しており、正確な原文はリンク先をご確認ください。AI の説明には誤りが含まれる可能性があるため、サービス仕様は公式資料で確認してください。
