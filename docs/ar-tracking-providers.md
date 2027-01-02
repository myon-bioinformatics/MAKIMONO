# AR追跡提供元: 比較と登録ゲート（#499）

親: myon-bioinformatics#907。目的はカメラ生映像を表示・保存・送信せず、
端末内で得た座標・信頼度・鮮度だけを PSWB の共通操作へ渡すこと。
**Hand は `hand-landmarker`（2027-01-01）、Pose は `pose-landmarker`（2027-01-02）として登録した**（`docs/browser-modules.md`）。
ランタイムは `@mediapipe/tasks-vision` **0.10.35** に固定する。現行の 1.5.0 は
`odml.pa.googleapis.com/v1/log` へ利用状況を毎分 POST し、オプションで止められない
（README の Privacy Notice と実物のバンドルで確認）。0.10.35 のバンドルには送信先の
アドレスが無く、渡した WASM とモデルのパスだけを取得する。Pose も同じ固定版で登録した。

## 候補の現状（2027-01-01 調査時点）

| 候補 | 座標形式 | ライセンス | 通信 | 状態 |
|---|---|---|---|---|
| MediaPipe Hand Landmarker | 手21点ランドマーク、端末内推論（公式ドキュメント確認） | 公式ガイド案内のモデルカードに Apache-2.0 表記。ただし `.task` バンドル内に LICENSE/NOTICE は無く（2027-01-01 実測）、公式 NOTICE は下記のとおり所在確定（配布物に無い） | 登録版 0.10.35 は自前配布の WASM・モデルのみで実 Chromium 検出を確認（下記ゲート）。一般 API 利用とは区別する | 登録済み（#514）。実機計測は未了 |
| MediaPipe Pose Landmarker | 身体33点ランドマーク、端末内推論（公式ドキュメント確認） | 公式モデルカード（BlazePose GHUM 3D）に Apache-2.0 表記。`.task` 内に LICENSE/NOTICE は無く、公式 NOTICE は下記のとおり所在確定（配布物に無い） | 登録版 0.10.35 は自前配布の WASM・モデルのみで実 Chromium 検出を確認（下記ゲート）。一般 API 利用とは区別する | 登録済み（2027-01-02）。実機計測は未了 |
| 合成座標アダプタ（既存） | 正規化座標・信頼度・鮮度を直接注入 | 自前 | なし | マージ済み PSWB #886 の追跡点入力ガードで接続済み。実追跡の代替ではない |

既存 `tools/build/browser-modules/vtuber-sources.toon` はカメラ/顔追跡を
明示的に除外している。追跡登録はその方針と分けて判断し、無条件採用しない。

日本語認識側は `kana-power-single`（必要時読込・固定 `68e701e…`・
数字経路と独立）が `docs/browser-modules.md` に登録済み（#500）。
本書の対象は追跡提供元のみ。

## 固定版アーティファクト（2027-01-01 公式実物で SHA 実測）

`latest` ではなく版固定 URL が存在し、複数の再配布記録が同一 SHA-256 を
示していた。2027-01-01 に公式固定版 URL から実物を取得し、下記 SHA-256 と
サイズが記録値と完全一致することを自前実測した。Pose Lite は 2027-01-02 にも
再取得して同じ SHA-256・サイズを再確認した。Hand は #514、Pose は 2027-01-02 の
登録で、どちらも実機計測は未了のまま残る。公式 NOTICE の所在は下記のとおり確定した。

| 候補 | 固定版 URL | 記録上の SHA-256 / サイズ |
|---|---|---|
| Hand Landmarker float16 v1 | `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task` | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` / 7,819,105 bytes |
| Pose Landmarker Lite float16 v1 | `https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task` | `59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a` / 5,777,746 bytes |

- 実物の中身（2027-01-01 実測）: 両 `.task` とも zip 形式で、内包物は
  detector / landmarks_detector の `.tflite` 2点のみ。LICENSE・NOTICE・
  README 相当のファイルは内包されておらず、`.tflite` 内の文字列にも
  Apache / Copyright / NOTICE 表記は無かった（`MediaPipe` のみ）。
  したがってモデル単体の NOTICE はアーティファクト外で所在を確定させる必要があった（下記で確定）。初回の照合時点では登録・配布
  していなかったが、Hand は後続 #514、Pose は 2027-01-02 に登録済み。
- Pose 側は公式モデルカード（BlazePose GHUM 3D、
  `https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf`）
  が Lite/Full/Heavy を Apache License 2.0 と明記すると複数記録が引用している。
  Hand 側も公式ガイド案内のモデルカードに Apache-2.0 表記がある（下記）。
  ただしカード確認はアーティファクト実物の照合ではなく、両 `.task` とも
  バンドル内に LICENSE/NOTICE が無いことを実測済みである。公式 NOTICE の
  所在は下記のとおり確定した。
- Web ランタイム `@mediapipe/tasks-vision`（Apache-2.0）の WASM fileset も
  モデルと同じく固定版を自前配布しなければ、CDN 取得が残って無通信にならない。
  必要時読込は明示 ON の後だけにし、初期表示では取得しない。
- 取得形を自前配布へ寄せても、推論中の外部通信（テレメトリ含む）は
  実ブラウザ観測で示すまで「無通信」と書かない。

### 公式資料で確認できた通信・実行条件（2027-01-01、実測ではない）

- [MediaPipe APIs 利用規約](https://developers.google.com/edge/mediapipe/legal/tos)
  （2026-04-07 改定）は入力の画像・動画などを端末内で処理する一方、
  更新・互換性情報の取得や、利用状況・性能・アプリ/媒体の一般属性・
  実行環境に関する計測情報を Google に送ることを明記し、必要な同意の
  取得を利用側に求めている。生映像の非送信と外部通信ゼロは別条件である。
  一般の Web 固定版をそのまま無通信要件に適合すると扱わない。登録した Hand
  0.10.35 の実 Chromium 検査範囲は下記ゲートのとおりであり、他版・実機の保証ではない。
- [Web 公式セットアップ](https://developers.google.com/edge/mediapipe/solutions/setup_web)
  （2026-12-18 更新）のオリジン間共有ストレージ（Cross-Origin Storage）は
  WASM 側とモデル側で既定が異なる。自動で `"*"` になるのは WASM 側だけ:
  明示的な `WasmFileset` を渡さない場合（`FilesetResolver.forVisionTasks()`
  の `basePath` 省略を含む）、モデルがローカルにあっても既定で Google の
  CDN（`www.gstatic.com`）から対応版 WASM を取得し、WASM の
  `crossOriginStorage` が自動で `"*"` になる。明示 `basePath` の
  `FilesetResolver.forVisionTasks(basePath)` や手組み `WasmFileset` は
  既定オフ。モデル側は自動有効化されず、
  `baseOptions.crossOriginStorage` を明示した場合だけ有効になる
  （未設定・`false` は無効、`modelAssetPath` と `modelAssetSha256` が必須、
  `modelAssetBuffer` とは併用不可）。`modelAssetSha256` の検証範囲も
  そのモデル側共有ストレージ使用時だけであり、共有ストレージを使わない
  構成では照合されないため、独立した原本 SHA 照合を省略しない。
  検討時は JS/WASM の版を一致させ、モデルを含む各資産の正規固定版を照合し、
  ローカルの `FilesetResolver.forVisionTasks(basePath)` と、WASM・モデル
  双方の共有ストレージ無効（明示しない）を前提とする。登録前に初期・
  明示 ON・推論・停止・再開を通して外部要求の有無を確認し、
  テレメトリが残る構成は採用しない。
- 同セットアップの Web 対象は WebAssembly 対応の Chrome、Edge、Safari、Firefox。
  CPU delegate も記載されているが、これだけでは各端末の実動作を証明しない。
  [Hand の公式比較値](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Web)
  は Pixel 6 / Full FP16 の平均パイプラインが CPU 17.12 ms、GPU 12.27 ms。
  Hand/Pose の CI Chromium/CPU での起動・検出時間は下記ゲートで記録する。
  本工房の実機での時間・ピーク RAM は未計測である。
- 公式 Hand/Pose ガイドが現在案内する
  [Hand Full カード](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) /
  [Pose Lite カード](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite)
  には Apache-2.0 表記、上記と一致する SHA、Pose Lite のサイズ
  5,777,746 bytes が記載されている。カード掲載値に加え、上記のとおりモデル実物の SHA は自前照合済みだが、
  個々のモデル・WASM の NOTICE は下記のとおり確定し、利用条件は公式カードと LICENSE で確定した。
  初回照合ではランタイムとモデルを登録・実行していなかった。後続 #514 の Hand は
  実 Chromium/CPU で実行済み、Pose も登録テストで実行する。

### 公式 NOTICE の所在確定（2027-01-02）

2027-01-02 に公式配布物を再確認し、Hand/Pose モデル単体の公式 NOTICE の
所在を「配布物に無い」と確定した。根拠は次の3点である。

- 公式リポジトリ `google-ai-edge/mediapipe` のルートには `LICENSE`
  （Apache License 2.0）があり、`NOTICE` ファイルは無い。
- 両 `.task` バンドル内にも LICENSE/NOTICE は無い（2027-01-01 実測、上記）。
- 登録ランタイム 0.10.35 のタグにも NOTICE は無く、LICENSE を同梱する
  （下記ゲート）。

Apache License 2.0 第4条(d)は、配布物に NOTICE ファイルが含まれる場合に
その内容の再掲を求める条件であり、含まれる NOTICE が無い本件では再掲すべき
NOTICE 本文が存在しない。したがって登録側の義務は、LICENSE の同梱と
本書・レシピでの出典明記（Google / MediaPipe、Apache-2.0、固定版と SHA）で
果たすものとし、存在しない NOTICE を自作して公式のもののように配らない。
版を上げる時は、新しい配布物に NOTICE が追加されていないかを再確認し、
追加されていればその本文を同梱する。

## PSWB へ提示する座標 API（合成接続 #886、Hand アダプタ #926/#927、実機検証 #885）

追跡器の生出力をそのまま渡さず、アダプタが次の1サンプルへ正規化する。
手21点も身体33点も同じ形にし、手を必須条件にしない（親 #907）。

```text
{
  t_ms:       単調時計のサンプル時刻（鮮度判定は受け手のガード）
  source:     "hand" | "pose" | "synthetic" | その他アダプタ名
  points:     [{x, y, z?, visibility?}]  画像正規化座標 0..1、原点は左上
  handedness: "left" | "right" | null   （手アダプタのみ）
  confidence: 0..1 | null               （無い追跡器は null、推測で埋めない）
  mirrored:   bool                      （鏡像表示前提の入力かどうか）
}
```

- 鏡像の反転はアダプタ側で一度だけ行い、`mirrored` で明示する。
  受け手は PSWB 正本 `camera-session.js`（`cameraSession`）と
  `hand.js` の `trackedHand`（#886 マージ済み）で、信頼度不足・鮮度切れ・
  飛び・喪失を判定し、未確定操作は取消して最後の確定状態を保つ。
  Hand の実追跡アダプタは PSWB #926 と #927 で実装済み。PSWB #885（open）
  では実機での接続・計測などを引き続き確認する。
- 生映像・画像・ランドマーク列の保存/送信はこの API に含めない。
  渡すのは上記サンプルだけで、履歴は受け手の既存操作履歴に寄せる。
- 既存コード・依存・サンプル資産は二重登録しない。モデル/ランタイムの
  固定資産登録は本書のゲートに従って MAKIMONO 側で行い、
  PSWB はアダプタとガードだけを持つ。

## 登録ゲート（Hand 2027-01-01 / Pose 2027-01-02、どちらも 0.10.35）

- [x] 固定版アーティファクトの SHA・ライセンス: ランタイムは npm integrity と Git blob、モデルはサイズと SHA-256 で固定。
      ランタイムは Apache-2.0（配布元リポジトリの同じタグの LICENSE を同梱、このタグに NOTICE は無い）、
      モデルは公式カードの Apache-2.0 表記（上記、SHA 一致）。モデル単体の公式 NOTICE は下記のとおり配布物に無いことを確定
- [x] 自前配布＋取得後の推論が外部アクセス無しで可能なこと: `test_hand_landmarker_browser` と
      `test_pose_landmarker_browser` が実 Chromium で、
      配布フォルダ以外のアドレスをすべて拒否して検出まで実行する。#514 のマージ後 CI
      [job 164357165153](https://github.com/myon-bioinformatics/MAKIMONO/actions/runs/53076229272/job/164357165153)
      の rest 検査は 203 件成功（固定テスト画像、空フレーム）。実機の通信を保証するものではない
- [x] CI CPU での起動・検出時間: 同じテストが起動と1回の検出の時間を `test-results/browser-modules/hand-landmarker/browser.json` と
      `test-results/browser-modules/pose-landmarker/browser.json` に残す
      （CI の CPU の値で、スマホの値ではない）
- [x] PSWB へ渡す API/座標形式（上記提案。`trackedHand`、PSWB #886）
- [ ] カメラ明示ON/OFF・権限拒否・遅延許可・route/hidden/pagehide での全track停止は利用側（PSWB `cameraSession`）の契約。
      実機での観測は未実施

版を上げる時は、新しいバンドルに送信先が無いことを先に読んで確かめる。

## 未検証

実機・スマホでの追跡精度、起動・検出時間とピーク RAM、実カメラの映像での検出、
実機での外部通信観測。
