"""Part 6C: the 'How IR Lab works' page (F1 / the ? button) - plain English and Arabic, one topic at a time.
The strip on top shows the path a document takes (files -> readers -> library -> index -> methods -> results) and lights up the step
the open topic is about.  The text is data (SECTIONS), so it can be tested and translated without a window."""
import tkinter as tk
from tkinter import ttk
import theme as T

C, SP, TY, F = T.C, T.SP, T.TYPE, T.FONT

# (icon, English title, English caption, Arabic title, Arabic caption)
FLOW = (("folder", "Your files", "any folder you add", "ملفاتك", "أي مجلد تضيفه"),
        ("file", "Readers", "pull the text out", "القارئ", "بيطلّع النص"),
        ("shield", "Library", "saved in library.db", "المكتبة", "محفوظة في قاعدة بيانات"),
        ("sliders", "Index", "which word is where", "الفهرس", "أي كلمة في أي مستند"),
        ("chart", "4 methods", "rank the matches", "٤ طرق", "بترتّب النتائج"),
        ("search", "Results", "best first, highlighted", "النتائج", "الأفضل الأول"))

# kinds: p = paragraph, b = bullet, code = line in a fixed font.  "{docs}", "{folders}" and "{ws}" are filled in with live numbers.
SECTIONS = [
    {"id": "overview", "step": None,
     "en": ("The big picture", [
         ("p", "IR Lab is a small search engine that runs entirely on your computer. It reads the documents in the folders you choose, remembers their text, and answers a question by showing the documents that match it best."),
         ("p", "Behind the one search box it runs four classic methods side by side (Boolean, TF-IDF + cosine, BM25 and a Hybrid), so you can see how each one ranks the very same documents. The Benchmark tab measures which method does best."),
         ("b", "Files: the folders you add, with any kind of document inside."),
         ("b", "Readers: pull the plain text out of every file."),
         ("b", "Library: keeps folders, files and text in a database, so the next start is instant."),
         ("b", "Index: a table of which words occur in which documents."),
         ("b", "Four methods: Boolean, TF-IDF + cosine, BM25 and Hybrid rank the matches."),
         ("b", "Results: the best documents, the sentence that matches, your words highlighted."),
         ("p", "Right now: {docs} documents from {folders}."),
     ]),
     "ar": ("الصورة الكبيرة", [
         ("p", "IR Lab محرك بحث صغير بيشتغل بالكامل على جهازك. بيقرا المستندات الموجودة في المجلدات اللي تختارها، وبيحفظ نصها، وبيجاوب على سؤالك بعرض المستندات الأنسب."),
         ("p", "ورا خانة البحث الواحدة بيشغّل أربع طرق بحث كلاسيكية جنب بعض (Boolean وTF-IDF وBM25 وHybrid) عشان تشوف كل طريقة بترتّب نفس المستندات إزاي. وتبويب Benchmark بيقيس أي طريقة أحسن."),
         ("b", "الملفات: المجلدات اللي بتضيفها وفيها أي نوع من المستندات."),
         ("b", "القارئ: بيطلّع النص العادي من كل ملف."),
         ("b", "المكتبة: بتحفظ المجلدات والملفات ونصوصها في قاعدة بيانات، فالتشغيل الجاي بيبقى فوري."),
         ("b", "الفهرس: جدول بيقول كل كلمة موجودة في أنهي مستندات."),
         ("b", "الطرق الأربع: Boolean وTF-IDF وBM25 وHybrid بترتّب النتايج."),
         ("b", "النتائج: أفضل المستندات، والجملة المطابقة، وكلماتك ملوّنة."),
         ("p", "دلوقتي: {docs} مستند من {folders}."),
     ])},
    {"id": "files", "step": 1,
     "en": ("Reading your files", [
         ("p", "The readers turn almost any file into plain text: text, code, Markdown and logs; CSV and JSON; HTML and XML; PDF (scanned pages through OCR when Tesseract is installed); Word, Excel and PowerPoint and their OpenDocument versions; EPUB, RTF and e-mail files; subtitles; images (OCR); and zip / tar archives, where every file inside becomes its own document."),
         ("p", "A file with a wrong extension is recognised from its content. Old .doc / .xls / .ppt files need LibreOffice for a full read, otherwise only readable fragments are taken. Arabic files saved as Windows-1256, Arabic presentation forms and Arabic-Indic digits are normalised, and reversed Arabic inside PDFs is repaired."),
         ("p", "A file that cannot be read is never hidden. It keeps a status and a plain reason in the Library tab, is tried again by itself up to 3 times, and can still be found by its name."),
     ]),
     "ar": ("قراءة ملفاتك", [
         ("p", "القارئ بيحوّل تقريبًا أي ملف لنص عادي: نصوص وأكواد وMarkdown وسجلات؛ CSV وJSON؛ HTML وXML؛ PDF (والصفحات الممسوحة ضوئيًا عن طريق OCR لو Tesseract متسطّب)؛ Word وExcel وPowerPoint ونسخ OpenDocument؛ EPUB وRTF وملفات الإيميل؛ ملفات الترجمة؛ الصور (OCR)؛ وملفات zip وtar اللي كل ملف جواها بيبقى مستند لوحده."),
         ("p", "الملف اللي امتداده غلط بيتعرّف من محتواه. ملفات doc وxls وppt القديمة محتاجة LibreOffice للقراءة الكاملة، وإلا بيتاخد منها أجزاء مقروءة بس. الملفات العربية المحفوظة بترميز Windows-1256 والحروف العربية المتصلة والأرقام الهندية بتتوحّد، والعربي المعكوس جوه PDF بيتصلّح."),
         ("p", "الملف اللي ما اتقراش عمره ما بيتخبّى. بياخد حالة وسبب بسيط في تبويب Library، وبيتعاد لوحده لحد ٣ مرات، وبتفضل تلاقيه باسمه."),
     ])},
    {"id": "library", "step": 2,
     "en": ("The library", [
         ("p", "Every folder you add, every file and its text is kept in a database (library.db) in the data folder. Starting the program reads nothing from your folders: it opens the database, which takes a few milliseconds for a normal library."),
         ("b", "Sync reads only files that are new or changed, forgets deleted ones, understands renames, and replaces the contents of a changed zip."),
         ("b", "A folder on an unplugged drive shows Offline and keeps its documents. A file that is still being written waits."),
         ("b", "Identical files (same SHA-1) are found and listed as duplicates."),
         ("b", "The folder watcher (every 5 seconds, you can switch it off) keeps the library up to date by itself."),
         ("b", "Syncing, re-reading and building the index run in background threads: the window never freezes and you can keep searching."),
         ("p", "Your own files are only read. IR Lab never changes, moves or deletes them."),
     ]),
     "ar": ("المكتبة", [
         ("p", "كل مجلد تضيفه وكل ملف ونصه بيتحفظ في قاعدة بيانات (library.db) داخل مجلد البيانات. تشغيل البرنامج مبيقراش حاجة من مجلداتك: بيفتح القاعدة بس، وده بياخد أجزاء من الثانية في مكتبة عادية."),
         ("b", "المزامنة بتقرا الملفات الجديدة والمتغيرة بس، وبتنسى المحذوف، وبتفهم إعادة التسمية، وبتبدّل محتوى الـ zip اللي اتغيّر."),
         ("b", "مجلد على فلاشة مفصولة بيظهر Offline ومستنداته بتفضل موجودة. والملف اللي لسه بيتكتب بيستنى."),
         ("b", "الملفات المتطابقة (نفس SHA-1) بتتكشف وبتظهر في قائمة المكررات."),
         ("b", "المراقب التلقائي (كل ٥ ثواني، وتقدر توقّفه) بيحدّث المكتبة لوحده."),
         ("b", "المزامنة وإعادة القراءة وبناء الفهرس بتشتغل في الخلفية: النافذة مبتهنجش وتقدر تكمّل بحث."),
         ("p", "ملفاتك بتتقرا بس. IR Lab مبيغيّرهاش ولا بينقلها ولا بيمسحها."),
     ])},
    {"id": "search", "step": 3,
     "en": ("Words, the index and the four methods", [
         ("p", "Before a search, every text is cut into words, lower-cased, and simple word forms are merged (searching, searched and searches all become search). Very common words (the, of, is) can be ignored. The index remembers which words occur in which documents, and how often."),
         ("b", "Boolean: strict rules with AND, OR, NOT and brackets, for example index AND (search OR query) NOT database. Quotes make an exact phrase. Matches are not ranked."),
         ("b", "TF-IDF + cosine: a word counts more when it is frequent in a document but rare in the collection; cosine measures how close the document is to your query."),
         ("b", "BM25: the improved formula used by real search engines. Repeating a word has diminishing returns (k1) and long documents are not favoured unfairly (b)."),
         ("b", "Hybrid: the Boolean rule first, then BM25 ranks what is left."),
         ("p", "Click a result to see why it was ranked there and the document with your words highlighted."),
     ]),
     "ar": ("الكلمات والفهرس والطرق الأربع", [
         ("p", "قبل البحث، كل نص بيتقطّع كلمات وبيتحوّل لحروف صغيرة وبتتوحّد أشكال الكلمة البسيطة (searching وsearched وsearches كلها بتبقى search). والكلمات الشائعة جدًا (the وof وis) ممكن تتجاهل. والفهرس بيفتكر أي كلمة في أنهي مستندات وكام مرة."),
         ("b", "Boolean: قواعد صارمة بـ AND وOR وNOT والأقواس، مثلًا index AND (search OR query) NOT database. وعلامات التنصيص بتعمل عبارة حرفية. والنتايج مش مترتبة."),
         ("b", "TF-IDF + cosine: الكلمة بتزيد قيمتها لما تكون كتير في المستند ونادرة في المجموعة؛ والـ cosine بيقيس قرب المستند من سؤالك."),
         ("b", "BM25: المعادلة المحسّنة اللي بتستخدمها محركات البحث الحقيقية. تكرار الكلمة فايدته بتقل (k1) والمستندات الطويلة مبتتفضّلش ظلم (b)."),
         ("b", "Hybrid: قاعدة Boolean الأول، وبعدين BM25 بيرتّب اللي فضل."),
         ("p", "اضغط على أي نتيجة تشوف ليه اترتبت كده، والمستند وكلماتك ملوّنة."),
     ])},
    {"id": "arabic", "step": 3,
     "en": ("Arabic and typing mistakes", [
         ("p", "Arabic words match whatever the spelling: with or without diacritics, stretched letters, أ / إ / ا, ة / ه, ى / ي, look-alike Persian letters and Arabic-Indic digits all give the same word."),
         ("p", "A light stemmer cuts prefixes (و ف بال كال لل ال), attached pronouns and plural / dual endings, so المستندات, مستند and للمستندات find each other. About 150 broken plurals (أوزان = وزن) come from a small word list, because no rule can find them. Short words are never cut (بحث, وزن, قانون stay whole)."),
         ("p", "If a word is in no document, IR Lab suggests the closest one (Did you mean ...?), in English and Arabic. Letters that sound or look alike in Arabic (ص / س, ض / ظ, ت / ط ...) cost less to swap. It also notices a wrong keyboard language: typing hgtivs gives الفهرس."),
     ]),
     "ar": ("العربي والأخطاء الإملائية", [
         ("p", "الكلمات العربية بتتطابق مهما اختلفت كتابتها: بتشكيل أو من غيره، حروف ممدودة، أ / إ / ا، ة / ه، ى / ي، حروف فارسية شبه العربية، والأرقام الهندية، كلها بتدّي نفس الكلمة."),
         ("p", "مجذّر خفيف بيشيل السوابق (و ف بال كال لل ال) والضمائر المتصلة ونهايات الجمع والمثنى، فكلمات زي المستندات ومستند وللمستندات بتلاقي بعض. وحوالي ١٥٠ جمع تكسير (أوزان = وزن) جاية من قائمة كلمات صغيرة، لأن مفيش قاعدة بتوصلها. والكلمات القصيرة عمرها ما بتتقطّع (بحث ووزن وقانون بتفضل زي ما هي)."),
         ("p", "لو كلمة مش موجودة في أي مستند، IR Lab بيقترح أقرب كلمة («هل تقصد ...؟») بالعربي والإنجليزي. والحروف اللي صوتها أو شكلها قريب (ص / س، ض / ظ، ت / ط ...) تكلفة استبدالها أقل. وبيلاحظ كمان لو الكيبورد على لغة غلط: كتابة hgtivs بتطلع الفهرس."),
     ])},
    {"id": "quality", "step": 4,
     "en": ("Measuring quality: P, R, F1 and MAP", [
         ("b", "Precision: of the documents shown, how many are really relevant."),
         ("b", "Recall: of all relevant documents, how many were found."),
         ("b", "F1: one number that balances the two."),
         ("b", "MAP: the average precision over many queries, the main score of the Benchmark tab."),
         ("p", "They appear when a query has judgments: pick a sample query, or double-click a result to mark it relevant (it turns green). A folder can bring its own judgments in a qrels.json file at its top."),
     ]),
     "ar": ("قياس الجودة: P وR وF1 وMAP", [
         ("b", "Precision (الدقة): من المستندات المعروضة، كام واحد فعلًا مناسب."),
         ("b", "Recall (الاسترجاع): من كل المستندات المناسبة، كام واحد اتلاقى."),
         ("b", "F1: رقم واحد بيوازن بين الاتنين."),
         ("b", "MAP: متوسط الدقة على استعلامات كتير، وهو الدرجة الأساسية في تبويب Benchmark."),
         ("p", "بيظهروا لما يكون للسؤال أحكام صلة: اختار سؤال جاهز، أو اضغط مرتين على نتيجة تعلّمها «مناسبة» (بتبقى خضرا). والمجلد ممكن يجيب أحكامه معاه في ملف qrels.json في أوله."),
     ])},
    {"id": "people", "step": None,
     "en": ("People, permissions and the activity log", [
         ("p", "Everyone signs in with their own account. The first person to open IR Lab creates the administrator. Passwords are never stored: only a salted PBKDF2 hash."),
         ("b", "Roles: Viewer (search and read), Editor (also export, benchmark, open folders and sync), Administrator (everything). An administrator can also give or take away a single permission for one person."),
         ("b", "Five wrong passwords lock an account for 5 minutes; you are signed out after 30 idle minutes (both can be changed in Admin > Settings)."),
         ("b", "The activity log records sign-ins, searches (switchable), exports, folder changes, health actions, user changes and refused attempts. Each entry is chained to the one before it, so Check integrity shows if anyone edited or removed an entry."),
         ("p", "If every administrator is locked out, someone with access to the computer can run the emergency command shown in Admin > Settings."),
     ]),
     "ar": ("الأشخاص والصلاحيات وسجل النشاط", [
         ("p", "كل شخص يدخل بحسابه. أول من يفتح IR Lab ينشئ حساب المدير. كلمات المرور مبتتخزنش أبدًا: بيتخزن بس hash مملّح (PBKDF2)."),
         ("b", "الأدوار: مشاهد (بحث وقراءة)، محرر (+ تصدير واختبار مرجعي وفتح مجلدات ومزامنة)، مدير (كل شيء). والمدير يقدر يدي أو يمنع صلاحية واحدة لشخص معيّن."),
         ("b", "خمس كلمات مرور غلط بتقفل الحساب ٥ دقايق؛ وبيتسجّل خروجك بعد ٣٠ دقيقة بدون نشاط (الاتنين تتغيّر من Admin > Settings)."),
         ("b", "سجل النشاط بيسجّل الدخول والبحث (ممكن توقّفه) والتصدير وتغييرات المجلدات وإجراءات الصحة وتغييرات المستخدمين والمحاولات المرفوضة. وكل سطر مربوط بالسطر اللي قبله، فزر Check integrity بيكشف لو حد عدّل أو مسح سطر."),
         ("p", "لو كل المديرين اتقفلوا، أي حد معاه وصول للجهاز يقدر يشغّل أمر الطوارئ المكتوب في Admin > Settings."),
     ])},
    {"id": "health", "step": None,
     "en": ("Health and self-repair", [
         ("p", "At every start IR Lab runs a quick check and only the housekeeping repairs nobody needs to be asked about (leftover temporary files, old damaged copies). The chip in the top bar (administrators only) shows the result: Healthy, warnings or problems. Click it to open Admin > Health."),
         ("p", "Admin > Health runs the full check: Python and tkinter, the data folder and free disk space, optional components (OCR, PDF, LibreOffice), library.db, every source folder, documents, accounts and the activity-log chain, the search engine itself (the index builds, all four methods answer, a document is found by its own title) and the program files. Each line says what was found and what to do, in English and Arabic."),
         ("b", "Fix what can be fixed: re-syncs, retries failed files, drops inconsistent rows, compacts the database, rebuilds a damaged library.db from the saved list of folders. A backup is saved first (the last 5 are kept)."),
         ("b", "Back up now: a consistent copy of library.db and accounts.db in the backups folder."),
         ("b", "Support bundle: a zip with the report and recent library events for whoever helps you. It holds no document text and no user accounts, but it can mention file names, so read it before you send it."),
         ("p", "It never touches your documents or folders, never deletes users or activity-log entries, never repairs a tampered activity log (that would hide who changed it), never deletes the documents of an unplugged drive and never repairs a damaged accounts.db silently."),
     ]),
     "ar": ("الصحة والإصلاح الذاتي", [
         ("p", "عند كل تشغيل بيعمل IR Lab فحص سريع وبينفّذ بس أعمال الصيانة اللي مش محتاجة إذن (ملفات مؤقتة متبقية، نسخ تالفة قديمة). والشريط الصغير في الشريط العلوي (للمديرين بس) بيعرض النتيجة: سليم أو تحذيرات أو مشاكل. اضغط عليه يفتح Admin > Health."),
         ("p", "Admin > Health بيعمل الفحص الكامل: بايثون وtkinter، ومجلد البيانات والمساحة الفاضية، والمكونات الاختيارية (OCR وPDF وLibreOffice)، وlibrary.db، وكل مجلد مصدر، والمستندات، والحسابات وسلسلة سجل النشاط، ومحرك البحث نفسه (الفهرس بيتبني، والطرق الأربع بترد، والمستند بيتلاقى بعنوانه)، وملفات البرنامج. كل سطر بيقول إيه اللي اتلاقى وإيه المطلوب، بالعربي والإنجليزي."),
         ("b", "Fix what can be fixed: بيعيد المزامنة، وبيعيد الملفات الفاشلة، وبيشيل الصفوف المتضاربة، وبيضغط القاعدة، وبيبني library.db التالفة من جديد من قائمة المجلدات المحفوظة. وبيحفظ نسخة احتياطية الأول (آخر ٥ نسخ بتفضل)."),
         ("b", "Back up now: نسخة سليمة من library.db وaccounts.db في مجلد backups."),
         ("b", "Support bundle: ملف zip فيه التقرير وآخر أحداث المكتبة لمن يساعدك. مفيهوش نص مستندات ولا حسابات مستخدمين، لكن ممكن يذكر أسماء ملفات، فاقراه قبل ما تبعته."),
         ("p", "البرنامج عمره ما بيلمس مستنداتك أو مجلداتك، ولا بيمسح مستخدمين أو أسطر من سجل النشاط، ولا بيصلّح سجل نشاط اتعدّل (لأن ده هيخبّي مين غيّره)، ولا بيمسح مستندات فلاشة مفصولة، ولا بيصلّح accounts.db التالف بصمت."),
     ])},
    {"id": "data", "step": 2,
     "en": ("Where your data lives", [
         ("p", "Everything stays on this computer. IR Lab does not use the internet and sends nothing anywhere."),
         ("code", "{ws}"),
         ("b", "library.db: folders, files and the text read from them. sources.json: a safety copy of the folder list."),
         ("b", "accounts.db: users, permissions and the activity log (kept apart, so rebuilding the library never touches users)."),
         ("b", "backups: the last 5 copies of each database.   sample_docs: the sample documents copied here on the first run."),
         ("p", "This is the program folder's workspace, or %APPDATA%\\IRLab when the program folder is read-only (for example Program Files). To move IR Lab to another computer, copy this folder."),
     ]),
     "ar": ("فين بياناتك", [
         ("p", "كل حاجة بتفضل على الجهاز ده. IR Lab مبيستخدمش الإنترنت ومبيبعتش حاجة لأي مكان."),
         ("code", "{ws}"),
         ("b", "library.db: المجلدات والملفات والنص المقروء منها. sources.json: نسخة أمان من قائمة المجلدات."),
         ("b", "accounts.db: المستخدمين والصلاحيات وسجل النشاط (منفصلة، فإعادة بناء المكتبة مبتلمسش المستخدمين)."),
         ("b", "backups: آخر ٥ نسخ من كل قاعدة.   sample_docs: المستندات التجريبية اللي اتنسخت هنا أول مرة."),
         ("p", "ده مجلد workspace جنب البرنامج، أو %APPDATA%\\IRLab لو مجلد البرنامج للقراءة فقط (زي Program Files). ولنقل IR Lab لجهاز تاني انسخ المجلد ده."),
     ])},
    {"id": "screens", "step": None,
     "en": ("Using the screens", [
         ("b", "Simple: one search box, the best documents with the matching sentence, click to read."),
         ("b", "Advanced: all four methods side by side, with sliders for k1 and b, options, and relevance marking."),
         ("b", "Benchmark: runs the prepared questions and compares the methods (needs the Benchmark permission)."),
         ("b", "Library: folders, sync status and files that need attention (needs the folders / sync permission)."),
         ("b", "Admin: users, activity log, health and settings (administrators)."),
         ("p", "Click the yellow Did you mean ... line to run the corrected query. Small messages (copied, saved) appear in the bottom-right corner."),
         ("p", "Ctrl+L focus the query box  ·  Up / Down move between results  ·  Esc clear  ·  Enter search and log  ·  Ctrl+O add a folder  ·  Ctrl+E export results  ·  F1 this page"),
     ]),
     "ar": ("استخدام الشاشات", [
         ("b", "Simple: خانة بحث واحدة، وأفضل المستندات مع الجملة المطابقة، واضغط للقراءة."),
         ("b", "Advanced: الطرق الأربع جنب بعض، مع مؤشرات k1 وb، وخيارات، وتعليم المستندات المناسبة."),
         ("b", "Benchmark: بيشغّل الأسئلة الجاهزة ويقارن الطرق (محتاج صلاحية الاختبار المرجعي)."),
         ("b", "Library: المجلدات وحالة المزامنة والملفات اللي محتاجة انتباه (محتاج صلاحية المجلدات / المزامنة)."),
         ("b", "Admin: المستخدمين وسجل النشاط والصحة والإعدادات (للمديرين)."),
         ("p", "اضغط على السطر الأصفر «هل تقصد ...؟» لتشغيل الاستعلام المصحّح. والرسائل الصغيرة (تم النسخ، تم الحفظ) بتظهر في الركن السفلي."),
         ("p", "Ctrl+L لخانة البحث  ·  ↑ ↓ للتنقل بين النتائج  ·  Esc للمسح  ·  Enter للبحث والتسجيل  ·  Ctrl+O لإضافة مجلد  ·  Ctrl+E لتصدير النتائج  ·  F1 للصفحة دي"),
     ])},
]
IDS = [s["id"] for s in SECTIONS]


def live_values(app):
    """Numbers and paths the text refers to, for the language lang: {'en': {...}, 'ar': {...}}."""
    try: n = len(app.docs)
    except Exception: n = 0
    try: m = len(app.lib.lib.sources())
    except Exception: m = 0
    try: ws = app.lib.ws
    except Exception: ws = ""
    return {"en": {"docs": f"{n:,}", "folders": f"{m} folder{'s' * (m != 1)}", "ws": ws}, "ar": {"docs": f"{n:,}", "folders": f"{m} مجلد", "ws": ws}}


def render(section, lang, vals):
    """-> (title, [(kind, text)]) with the live numbers filled in.  Pure function: no window needed."""
    title, blocks = section[lang]
    return title, [(k, t.format(**vals[lang]) if "{" in t else t) for k, t in blocks]


class HowItWorks(tk.Toplevel):
    def __init__(self, app, section=None, lang="en"):
        super().__init__(app); self.app = app; self.lang = lang; self.idx = 0; self.cards = []; self.navb = []
        self.title("How IR Lab works"); self.configure(bg=C["bg"]); self.geometry("1000x680"); self.minsize(760, 500)
        top = tk.Frame(self, bg=C["bg"]); top.pack(fill="x", padx=SP["l"], pady=(SP["l"], SP["s"]))
        tk.Label(top, text="How IR Lab works", bg=C["bg"], fg=C["navy"], font=(F, TY["h1"], "bold")).pack(side="left")
        seg = tk.Frame(top, bg=C["bg"]); seg.pack(side="right"); self.lb = {}
        for code, text in (("en", "English"), ("ar", "العربية")):
            self.lb[code] = T.button(seg, text, lambda c=code: self.set_lang(c), None, "Seg.TButton"); self.lb[code].pack(side="left", padx=(SP["xs"], 0))
        strip = tk.Frame(self, bg=C["bg"]); strip.pack(fill="x", padx=SP["l"], pady=(0, SP["s"]))
        for i, (ic, *_t) in enumerate(FLOW):
            if i: tk.Label(strip, image=T.icon("arrow_right", "sub"), bg=C["bg"]).pack(side="left", padx=2)
            card = tk.Frame(strip, bg=C["card"], highlightbackground=C["line"], highlightthickness=1); card.pack(side="left", fill="x", expand=True)
            im = tk.Label(card, image=T.icon(ic, "sub"), bg=C["card"]); im.pack(pady=(SP["s"], 0))
            t1 = tk.Label(card, bg=C["card"], fg=C["navy"], font=(F, TY["body"], "bold")); t1.pack()
            t2 = tk.Label(card, bg=C["card"], fg=C["sub"], font=(F, TY["small"]), wraplength=120); t2.pack(pady=(0, SP["s"]))
            self.cards.append((card, im, t1, t2, ic))
        body = tk.Frame(self, bg=C["bg"]); body.pack(fill="both", expand=True, padx=SP["l"], pady=(0, SP["l"]))
        self.nav = tk.Frame(body, bg=C["bg"]); self.nav.pack(side="left", fill="y", padx=(0, SP["m"]))
        for i, s in enumerate(SECTIONS):
            b = T.button(self.nav, "", lambda i=i: self.show(i), None, "Seg.TButton"); b.pack(fill="x", pady=(0, SP["xs"])); self.navb.append(b)
        fr = tk.Frame(body, bg="white", highlightbackground=C["line"], highlightthickness=1); fr.pack(side="left", fill="both", expand=True)
        self.tx = tx = tk.Text(fr, wrap="word", relief="flat", bg="white", fg=C["ink"], font=(F, 11), padx=22, pady=14, highlightthickness=0, spacing2=3)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tx.yview); tx.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); tx.pack(side="left", fill="both", expand=True)
        for pre, just in (("", "left"), ("r", "right")):
            tx.tag_configure(pre + "h1", font=(F, 15, "bold"), foreground=C["navy"], spacing3=8, justify=just)
            tx.tag_configure(pre + "p", spacing3=6, justify=just)
            tx.tag_configure(pre + "b", spacing3=4, justify=just, lmargin1=18 if not pre else 0, lmargin2=34 if not pre else 0, rmargin=0 if not pre else 18)
        tx.tag_configure("code", font=("Consolas", 10), background=C["stripe"], spacing3=8, lmargin1=8, lmargin2=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.show(IDS.index(section) if section in IDS else 0)

    # ------------------------------------------------------------------
    def set_lang(self, code): self.lang = code; self.show(self.idx)

    def show_id(self, section):
        if section in IDS: self.show(IDS.index(section))

    def show(self, i):
        self.idx = i; ar = self.lang == "ar"; vals = live_values(self.app); sec = SECTIONS[i]
        for code, b in self.lb.items(): b.config(style="SegOn.TButton" if code == self.lang else "Seg.TButton")
        for j, b in enumerate(self.navb): b.config(text=SECTIONS[j][self.lang][0], style="SegOn.TButton" if j == i else "Seg.TButton")
        step = sec["step"]
        for j, (card, im, t1, t2, ic) in enumerate(self.cards):
            on = step == j; fl = FLOW[j]; bg = C["soft2"] if on else C["card"]
            card.config(bg=bg, highlightbackground=C["accent"] if on else C["line"]); im.config(bg=bg, image=T.icon(ic, "accent" if on else "sub"))
            t1.config(bg=bg, text=fl[3] if ar else fl[1]); t2.config(bg=bg, text=fl[4] if ar else fl[2])
        title, blocks = render(sec, self.lang, vals); tx = self.tx; r = "r" if ar else ""
        tx.config(state="normal"); tx.delete("1.0", "end"); tx.insert("end", title + "\n", r + "h1")
        for kind, text in blocks:
            if kind == "code": tx.insert("end", text + "\n", "code")
            elif kind == "b": tx.insert("end", ("•  " if not ar else "") + text + ("  •" if ar else "") + "\n", r + "b")
            else: tx.insert("end", text + "\n", r + "p")
        tx.config(state="disabled")
