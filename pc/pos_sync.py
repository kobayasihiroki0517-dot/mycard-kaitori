"""DMMマイカPOS（pos.mycalinks.com）の買取価格を、Webの買取表（kaitori.mycardshop.jp）と同じ価格にそろえる。

使い方（コマンドプロンプトで、このファイルがあるフォルダから）
  python pos_sync.py diff              … POSの最新CSVとWebの価格を比べ、変更一覧とアップロード用CSVを作る（POSは変えない）
  python pos_sync.py diff --test 1     … 試験用：変更のうち1件だけのアップロード用CSVを作る
  python pos_sync.py upload            … 作ったCSVをPOSの「CSVアップロード」から反映（画面で確認してから）
  python pos_sync.py inspect           … 初回のみ：POSの画面の作り（ボタンの位置など）を記録してファイルに保存

・POSの商品マスタCSVは、このパソコンの「ダウンロード」フォルダ（またはドライブの POS取込 フォルダ）の最新の item_*.csv を使う
・Webの価格は https://kaitori.mycardshop.jp/pos_prices.json（毎日の更新で作り直される）
・買取保証（1cm10円など）のカードは書き込まない
・POSのログインはこのツールが開くブラウザで、ご自身で行う（パスワードはどこにも保存しない。ログイン状態だけ pos_profile フォルダに残る）
"""
import csv, glob, html, io, json, os, re, sys, urllib.request, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'POS書き込み')
PRICES_URL = 'https://kaitori.mycardshop.jp/pos_prices.json'


def csv_folders():
    """商品マスタCSVを探す場所：Googleドライブの POS取込 フォルダ（あれば）と、このパソコンの「ダウンロード」フォルダ"""
    out = []
    for d in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
        for md in ('マイドライブ', 'My Drive'):
            p = f'{d}:\\{md}\\MyCard買取表\\POS取込'
            if os.path.isdir(p):
                out.append(p)
    dl = os.path.join(os.path.expanduser('~'), 'Downloads')
    if os.path.isdir(dl):
        out.append(dl)
    return out


def latest_item_csv():
    fs = [f for d in csv_folders() for f in glob.glob(os.path.join(d, '*.csv'))
          if os.path.basename(f).lower().startswith('item')]
    if not fs:
        sys.exit('商品マスタのCSV（item_〜.csv）が見つかりません。POSの「商品マスタ」→「ダウンロード」で保存してください'
                 '（「ダウンロード」フォルダか、ドライブの POS取込 フォルダを探します）')
    return max(fs, key=os.path.getmtime)


def read_csv(path):
    raw = open(path, 'rb').read()
    for enc in ('utf-8-sig', 'cp932'):
        try:
            text = raw.decode(enc); break
        except UnicodeDecodeError:
            continue
    return list(csv.reader(io.StringIO(text))), enc


def exp_norm(s):
    return re.sub(r'[-\s]', '', str(s or '')).upper()


def name_norm(s):
    return re.sub(r'[（(].*?[）)]', '', re.sub(r'[\s　]', '', str(s or '')))


def is_mirror(s):
    return bool(re.search(r'ミラー|ボール', str(s or '')))


def web_prices():
    with urllib.request.urlopen(urllib.request.Request(PRICES_URL + '?t=' + str(datetime.datetime.now().timestamp()),
                                                       headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
        j = json.loads(r.read().decode('utf-8'))
    idx = {}
    for c in j['cards']:
        m = re.match(r'^(\w+)', c['num'] or '')
        if not m:
            continue
        key = (exp_norm(c['exp']), m.group(1).lstrip('0') or '0', name_norm(c['name']), c['sp'] if is_mirror(c['sp']) else '')
        idx.setdefault(key, c['price'])
    return idx, j.get('updated', '')


def diff(test=0):
    os.makedirs(OUT, exist_ok=True)
    src = latest_item_csv()
    rows, enc = read_csv(src)
    head = rows[0]
    col = {h: i for i, h in enumerate(head)}
    for need in ('商品マスタID', 'エキスパンション', 'カード番号', '商品名', 'レアリティ', '買取価格'):
        if need not in col:
            sys.exit(f'CSVに「{need}」の列がありません（POSのCSVの形式が変わった可能性があります）')
    prices, updated = web_prices()
    changes = []
    for r in rows[1:]:
        if len(r) <= col['買取価格'] or not r[col['商品マスタID']]:
            continue
        m = re.match(r'^(\w+)', r[col['カード番号']] or '')
        if not m:
            continue
        rr = r[col['レアリティ']]
        key = (exp_norm(r[col['エキスパンション']]), m.group(1).lstrip('0') or '0', name_norm(r[col['商品名']]), rr if is_mirror(rr) else '')
        new = prices.get(key)
        if new is None:
            continue
        old = re.sub(r'[^\d]', '', r[col['買取価格']] or '')
        if old != '' and int(old) == new:
            continue
        changes.append((r, old, new))
    changes.sort(key=lambda x: -x[2])
    if test:
        changes = changes[:test]
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    up = os.path.join(OUT, f'upload_{stamp}.csv')
    with open(up, 'w', encoding=enc, newline='') as f:   # 元のCSVと同じ文字コード・同じ列で、変更する行だけ
        w = csv.writer(f)
        w.writerow(head)
        for r, old, new in changes:
            r2 = list(r) + [''] * (len(head) - len(r))
            r2[col['買取価格']] = str(new)
            w.writerow(r2)
    # 確認用の一覧（ブラウザで開く）
    rep = os.path.join(OUT, f'変更一覧_{stamp}.html')
    tr = ''.join(f"<tr><td>{html.escape(r[col['エキスパンション']])}</td><td>{html.escape(r[col['カード番号']])}</td>"
                 f"<td>{html.escape(r[col['商品名']])}</td><td>{html.escape(r[col['レアリティ']])}</td>"
                 f"<td class=n>{('¥{:,}'.format(int(old))) if old else '（空欄）'}</td><td class=n><b>¥{new:,}</b></td>"
                 f"<td class=n>{'' if not old else ('+' if new > int(old) else '') + '{:,}'.format(new - int(old))}</td></tr>"
                 for r, old, new in changes)
    open(rep, 'w', encoding='utf-8').write(f"""<!doctype html><meta charset=utf-8><title>POS買取価格の変更一覧</title>
<style>body{{font-family:sans-serif;margin:24px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:4px 8px}}.n{{text-align:right}}th{{background:#231916;color:#fff}}</style>
<h1>POS買取価格の変更一覧（{len(changes)}件）</h1>
<p>POSのCSV：{html.escape(os.path.basename(src))}／Webの価格：{html.escape(updated)}</p>
<table><tr><th>エキスパンション</th><th>番号</th><th>商品名</th><th>レアリティ</th><th>今のPOS</th><th>新しい価格</th><th>差</th></tr>{tr}</table>""")
    print(f'変更 {len(changes)} 件')
    print('  確認用の一覧：', rep)
    print('  アップロード用CSV：', up)
    os.startfile(rep) if hasattr(os, 'startfile') else None


def upload():
    fs = sorted(glob.glob(os.path.join(OUT, 'upload_*.csv')), key=os.path.getmtime)
    if not fs:
        sys.exit('先に「python pos_sync.py diff」で アップロード用CSV を作ってください')
    path = fs[-1]
    n = sum(1 for _ in open(path, encoding='utf-8-sig', errors='ignore')) - 1
    print(f'アップロードするCSV：{path}（{n}件）')
    if input('このCSVをPOSに反映します。よろしければ yes と入力して Enter：').strip().lower() != 'yes':
        sys.exit('中止しました')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(os.path.join(HERE, 'pos_profile'), headless=False, accept_downloads=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto('https://pos.mycalinks.com/auth/item')
        input('POSの画面が開きました。「商品マスタ」の画面が表示されたら Enter（ログインが必要なら、開いたブラウザでご自身でログインしてください）：')
        upload_steps(page, path)
        input('POSの画面で反映結果を確認したら Enter（ブラウザを閉じます）：')
        ctx.close()


def upload_steps(page, path):
    """商品マスタ →「CSVアップロード」→ 商品マスタ関連のファイル選択に CSV、対象データは「買取価格」だけにチェック"""
    import re as _re
    page.get_by_role('button', name='CSVアップロード').first.click()
    page.get_by_text('CSVファイル アップロード').first.wait_for(timeout=30000)
    page.wait_for_timeout(1000)
    # 商品マスタ関連（ページの一番上）のファイル欄
    page.locator('input[type=file]').first.set_input_files(path)
    # 対象データ：商品マスタ関連の欄にあるチェックをすべて外し、「買取価格」だけ付ける
    card = page.locator('.MuiCard-root').first
    labels = card.locator('label.MuiFormControlLabel-root')
    for i in range(labels.count()):
        lb = labels.nth(i)
        name = lb.inner_text().strip()
        box = lb.locator('input[type=checkbox]')
        want = (name == '買取価格')
        if box.is_checked() != want:
            lb.click()
    checked = [labels.nth(i).inner_text().strip() for i in range(labels.count())
               if labels.nth(i).locator('input[type=checkbox]').is_checked()]
    print('対象データ（チェックあり）：', '、'.join(checked) or 'なし')
    if checked != ['買取価格']:
        raise SystemExit('「買取価格」だけにチェックできませんでした。画面を確認してください（アップロードはしていません）')
    print('ファイル：', os.path.basename(path))
    if input('画面で「ファイル」と「対象データ＝買取価格だけ」を確認しました。アップロードするなら yes と入力して Enter：').strip().lower() != 'yes':
        raise SystemExit('中止しました（アップロードはしていません）')
    card.get_by_role('button', name=_re.compile('^アップロード$')).click()
    print('アップロードを押しました。確認の画面が出たら内容を見て進めてください。右上の「進捗確認」で結果を確認できます。')


def inspect():
    """POSの商品マスタ画面と「CSVアップロード」の画面のHTMLを保存（自動操作を正確に作るため。パスワードは含まれない）"""
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(os.path.join(HERE, 'pos_profile'), headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto('https://pos.mycalinks.com/auth/item')
        input('① 開いたブラウザでログインし、「商品マスタ」の画面を表示したら Enter：')
        open(os.path.join(OUT, 'inspect_1_商品マスタ.html'), 'w', encoding='utf-8').write(page.content())
        input('② 画面の「CSVアップロード」を押して、ファイルを選ぶ画面（ダイアログ）を表示したら Enter（ファイルは選ばず、アップロードもしないでください）：')
        open(os.path.join(OUT, 'inspect_2_CSVアップロード.html'), 'w', encoding='utf-8').write(page.content())
        page.screenshot(path=os.path.join(OUT, 'inspect_2_CSVアップロード.png'), full_page=True)
        input('③ ダイアログを閉じて（キャンセル）、「ダウンロード」を押して出る画面を表示したら Enter（ダウンロードはしなくて大丈夫です）：')
        open(os.path.join(OUT, 'inspect_3_ダウンロード.html'), 'w', encoding='utf-8').write(page.content())
        page.screenshot(path=os.path.join(OUT, 'inspect_3_ダウンロード.png'), full_page=True)
        ctx.close()
    print('保存しました：', OUT)
    print('このフォルダの inspect_ で始まる5つのファイルを送ってください')


if __name__ == '__main__':
    if sys.argv[1:2] == ['inspect']:
        inspect(); sys.exit()
    a = sys.argv[1:]
    if a[:1] == ['diff']:
        diff(int(a[a.index('--test') + 1]) if '--test' in a else 0)
    elif a[:1] == ['upload']:
        upload()
    else:
        print(__doc__)
