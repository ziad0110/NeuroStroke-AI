# NeuroStroke AI — Evidence Studio

منصة بحثية للسكتة الدماغية الإقفارية بصور MRI. النسخة الأولى تنفذ أساس المنصة ومساحة StrokeLens، مع عينة NIfTI هندسية اصطناعية حقيقية قابلة للعرض، وليست صورة التصميم المرجعي.

لاستكشاف تشريح الدماغ بدل عينة الاختبار، افتح **[مستكشف الدماغ](http://localhost:3000/anatomy)**. يعرض حجم T1w مرجعيًا من McGill / MNI مشتقًا من MRI بشري، مع دوران وتقريب وقطع داخلي وشرائح متحركة. هو متوسط تشريحي لأدمغة سليمة، وليس حالة سكتة أو تنبؤًا. تبويب منفصل يعرض مجسم Z-Anatomy؛ لا نفترض تسجيل المرجعين مع بعضهما أو مع فحوصك. [المصدر والترخيص وإعادة التحضير](assets/anatomy/mni-icbm152-2009c/README.md).

**Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.**

للتعرف على الأدوات، افتح **[ابدأ هنا](http://localhost:3000/guide)**: دليل عربي/إنجليزي للميزات، وقاموس مصطلحات، وجولة من خمس خطوات على العينة الاصطناعية. يمكنك التبديل بين العرض المبسّط والمتقدم من الشريط العلوي؛ تُحفظ طريقة العرض على جهازك مع بقاء الأدوات والصلاحيات. اقرأ أيضًا [دليل الفريق والمناقشة بالعربية](docs/FEATURE_GUIDE_AR.md).

## تشغيل محلي على Windows

المتطلبات: Node.js 24، npm، و[uv](https://docs.astral.sh/uv/getting-started/installation/). يقوم uv بتثبيت Python 3.12 عند الحاجة. لا يلزم GPU. من جذر المشروع:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup-local.ps1
```

النافذة الأولى:

```powershell
cd services/api
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

النافذة الثانية، من جذر المشروع:

```powershell
npm run dev
```

افتح <http://localhost:3000> ثم **Sign in → Enter synthetic demo**. انتقل إلى Overview → Open workspace. API موثق في <http://localhost:8000/docs>، وحالته <http://localhost:8000/api/v1/health>.

الوضع المحلي يستخدم **SQLite + ملفات خاصة محلية + مهام thread** في `data/` حتى يمكن تطوير الواجهة دون Docker. هذه بدائل تطوير صريحة، وليست PostgreSQL/MinIO/Redis. لا تنسخ قاعدة SQLite إلى PostgreSQL. ملفات `.env` و`data/` مستثناة من Git. يعمل API من مجلد `services/api` لأن مسارات `.env` والبيانات نسبية إليه.

## تشغيل المكدس المطلوب عبر Docker Desktop

ثبّت Docker Desktop وشغّل Linux containers. أوقف الخوادم المحلية لتفريغ المنفذين 3000 و8000، ثم:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup-docker.ps1
docker compose ps
docker compose logs --tail 50 api worker
```

البرنامج ينشئ أسرارًا عشوائية في `.env` دون طباعتها، ويشغل PostgreSQL 17 وRedis وMinIO الخاص وAlembic وFastAPI وCelery وNext.js. نفس رابط الواجهة. لا تنفّذ SQL المرفق؛ Alembic وحده ينشئ الجداول المستخدمة. بيانات الحاويات في named volumes. للإيقاف مع الاحتفاظ بها: `docker compose down`.

**لم يُشغّل Compose في بيئة التنفيذ الحالية لعدم توفر Docker أو خادم PostgreSQL.** إعداد الحاويات يحتاج smoke test فعليًا على جهاز يتوفر فيه Docker، خاصة جاهزية MinIO وعمل Celery. لا تمثل اختبارات SQLite تحققًا من PostgreSQL.

## ما يعمل

- Landing، دخول Demo ودخول بكلمة مرور Argon2، Dashboard من API، مكتبة فحوص وتصفية، تسجيل فحص ورفع DWI/ADC/FLAIR، وتفاصيل geometry.
- StrokeLens باستخدام NiiVue: محوري/سهمي/إكليلي/متعدد المحاور/3D، تكبير وتحريك ومؤشر مقاطع، قناع اصطناعي قابل للتبديل والشفافية واللون، ومقارنة منزلق متزامنة مع الأصل.
- مجسم تشريحي تفاعلي من Z-Anatomy / BodyParts3D: دوران وتكبير وزوايا عرض، وشفافية وألوان وإضاءة. افتح **المرجع التشريحي** أو زر **3D** داخل مساحة العمل. هو مرجع تعليمي عام غير محاذى للفحص، ولا تُسقط عليه أقنعة المستخدم أو قياساته. الأصل والتحويلات والإسناد وترخيص CC BY-SA 4.0 في [توثيق المجسم](assets/anatomy/z-anatomy-brain/README.md). تُجهز الملفات محليًا تلقائيًا قبل التشغيل والبناء.
- Lesion DNA: حجم القناع عبر determinant للـaffine، مكونات متصلة، bounding box، مركز عالمي، وتوزيع المقاطع، مع إصدار الطريقة وSHA-256 للمصدر.
- معاينة noise/intensity محلية وحتمية باستخدام seed على العينة الاصطناعية. ليست اختبار متانة نموذج؛ لا يُشغّل AI ولا تحسب Dice.
- مهام Demo غير متزامنة وحالات polling وحفظ سجل أحداث حقيقي. نتيجة المسار **قناع null وقياسات null**، حتى عند نجاح المهمة.
- لغة عربية RTL وإنجليزية LTR، مظهر داكن وفاتح، تفضيلات محلية، وسم بحثي، تصدير سجل JSON وطباعة سجل عبر المتصفح.
- جميع مسارات الوحدات مرتبطة؛ الوحدات اللاحقة تعرض حالتها وسبب عدم تفعيلها. لوحة Admin محمية على الخادم.

## ما ينتظر المرحلة التالية

Human × AI (التحرير/النسخ/قرارات المراجعين)، datasets/snapshots وتقسيم subjects، التجارب والتقييمات، مقارنة النماذج، تقارير PDF عربية بقوالب وسجل دائم، ومحرر إدارة المستخدمين. لا توجد endpoints مزيفة لهذه العمليات. TrustMap غير متاح حتى توفير probability maps وطريقة موثقة. ملف أوزان النموذج غير موجود، و`RealModelAdapter` نقطة تكامل غير مفعلة. راجع [التقدم](docs/PROGRESS.md) و[عقد فريق AI](docs/MODEL_INTEGRATION.md).

## التحقق

من جذر المشروع، أوقف عملية الويب قبل البناء ثم أعد تشغيلها بعد نجاحه. اترك API يعمل، وشغّل الويب قبل اختبارات المتصفح:

```powershell
npm run typecheck
npm run lint
npm run build
npm run start --workspace apps/web
```

ومن نافذة أخرى:

```powershell
npm run format:check
npm run test:e2e
```

Playwright يستخدم Chrome المثبت. يمكن تغيير `channel` في `apps/web/playwright.config.ts` إلى `msedge` أو تثبيت Chromium وإزالة `channel`. اختبارات الواجهة تستخدم مساحة Demo الحالية وتُنشئ فحوصًا بأكواد `TEST-*` عند اختبار الرفع؛ استخدم قاعدة تطوير مخصصة للاختبارات. اختبارات Python تستخدم قاعدة ومخزنًا مؤقتين منفصلين تمامًا:

```powershell
cd services/api
uv run pytest -q
uv run ruff check app tests
uv run ruff format --check app tests migrations
uv run alembic check
```

بناء الإنتاج المحلي: `npm run build` ثم `npm run start --workspace apps/web`، مع بقاء API قيد التشغيل. أوقف الويب العامل أولًا، سواء كان dev أو standalone؛ قد يقفل Windows مجلد standalone ويمنع استبداله أثناء البناء (`EBUSY`).

إنشاء حساب حقيقي (من مجلد API، كلمة المرور تُطلب دون إظهارها):

```powershell
uv run python -m app.manage --email researcher@example.org --name Researcher --project LAB-01 --role researcher
```

تعطيل الدخول التجريبي: `DEMO_MODE=false`. لا يوجد تسجيل عام أو استعادة كلمات مرور في هذا الإصدار.

## ملفات المشروع

`apps/web/` الواجهة، `services/api/` الخلفية وmigrations والاختبارات، `services/worker/` تشغيل العامل، `infra/docker/` صور الحاويات، `docs/` المعمارية والقرارات والتقدم. بقيت الملفات المرجعية الأصلية الأربعة دون تعديل. هذه نسخة تطوير بحثي محلية؛ البيانات الحقيقية والنشر الخارجي يتطلبان إكمال ضوابط الخصوصية والتحقق المذكورة في التوثيق.

## Research workflow update — 2026-10-17

Datasets, immutable annotation versions/review, mask comparison/evaluation, Arabic/English server PDF history and project membership/session controls now have real APIs and UI. Read [the progress record](docs/PROGRESS.md), [model service contract 1.0](docs/MODEL_INTEGRATION.md) and [local operations/restore guide](docs/OPERATIONS.md) for current scope and remaining gates.

For a persistent Windows local session after setup, run `powershell -ExecutionPolicy Bypass -File scripts/start-local.ps1 -Build`. After code changes, add `-Restart`; stop only the recorded processes with `scripts/stop-local.ps1`. The app remains at http://localhost:3000. New data-library APIs use pagination; the legacy `/studies` array remains capped at 200 and should not be used for full library searches.
