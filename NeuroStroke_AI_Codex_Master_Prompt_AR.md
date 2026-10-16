# البرومت الرئيسي لتنفيذ NeuroStroke AI — موجّه إلى Codex

أنت الآن تعمل بصفة Principal Software Architect + Senior Full-Stack Engineer + Medical Imaging Engineer + UI/UX Designer + Research Software Engineer. مهمتك **بدء تطوير مشروع فعلي وقابل للتشغيل** باسم **NeuroStroke AI — Evidence Studio**، وليس كتابة خطة نظرية أو إنتاج واجهة شكلية فقط. اقرأ الطلب كاملًا، افحص الملفات والمشروع القائم، ثم ابدأ التنفيذ على مراحل واضحة دون انتظار موافقتي بين الخطوات العادية. لا تنشئ ادعاءات طبية ولا تعرض نتائج ذكاء اصطناعي مصطنعة على أنها حقيقية.

## 1) رؤية المشروع وحدوده

NeuroStroke AI منصة ويب بحثية مبتكرة ومتخصصة **حصريًا في السكتة الدماغية الإقفارية Ischemic Stroke**، لتحليل فحوص الرنين المغناطيسي للدماغ، وتجزئة مناطق الآفات الناتجة عن السكتة، واستكشافها بصريًا، وحساب خصائصها الهندسية، ومراجعة أقنعة التجزئة، وتشغيل اختبارات متانة النموذج، وإدارة البيانات والتجارب والتقارير. شعار التجربة: **Explore the Lesion. Examine the Evidence. Challenge the Model.**

* بيانات البدء المستهدفة: فحوص MRI تتضمن DWI وADC وFLAIR بحسب النموذج والبيانات المتاحة، خاصة ISLES 2022؛ دعم مجموعات أخرى مثل ISLES 2026 لاحقًا بعد التحقق من الترخيص والتوافق. لا تخلط بين T1 وDWI/ADC/FLAIR، ولا بين السكتة الإقفارية والنزيف الدماغي.
* فريق آخر مسؤول عن تدريب النماذج. صمّم API واستدلالًا قابلاً للاستبدال لكي أستطيع تطوير الواجهة والخلفية قبل تسلم أوزان النموذج.
* المشروع بحثي/تعليمي: **Research Use Only — Not for Clinical Diagnosis or Treatment Decisions**، ظاهر في المواقع التي تعرض نتائج التحليل أو التقارير.
* لا تقدّم اكتشافًا مؤكدًا، أو توصيات علاج، أو توقيت السكتة، أو توقعات سريرية دون نموذج وبيانات وتحقق علمي متخصص.

## 2) قاعدة التنفيذ الإلزامية

1. افحص شجرة المشروع، الملفات الحالية، أوامر التشغيل، الإصدارات والاعتماديات. إذا كان المستودع فارغًا، أسّس Monorepo جديدًا. إذا وجدت شيفرة، لا تحذفها أو تستبدلها بلا ضرورة، واستفد منها.
2. إن وجدت الملفات المرفقة `NeuroStroke_AI_PostgreSQL_Schema_v1.sql` و`a_detailed_futuristic_dark_themed_ui_dashboard_il.png` فافحصهما أولاً؛ الأول مرجع أولي لقاعدة البيانات (27 جدولًا)، والثاني **مرجع بصري** لا صورة ثابتة توضع بدل الواجهة. إن لم تجدهما، ابدأ على أساس المواصفات أدناه واذكر الغياب في التقرير، ولا تتوقف.
3. قدّم خطة تنفيذ قصيرة بترتيب الأولويات، **ثم نفّذ مباشرة** المرحلة التأسيسية والواجهة التفاعلية الأولى. لا تكتفِ بالخطة أو صور Mockup أو ملفات README.
4. في نهاية كل مرحلة: شغّل أوامر البناء والفحص والاختبارات المتاحة، أصلح أخطاءها، وأخبرني بما يعمل بالفعل وما هو Demo وما ينتظر النموذج الحقيقي.
5. لا تخترع نتائج Dice أو نسبة ثقة أو أحجام إصابات أو سجلات مرضى حقيقية. بيانات العرض يجب أن تحمل علامة واضحة **Demo / Synthetic / Sample — Not a Medical Result**. لا تملأ لوحة التحكم بأرقام توحي بأنها مستخرجة من نماذج حقيقية.
6. إن احتجت قرارًا غير حاسم، اختر حلًا عمليًا قابلاً للتغيير ودوّنه في `docs/DECISIONS.md`. لا تطرح أسئلة إلا عند وجود عائق يمنع الاستمرار، مثل أسرار أو بيانات مطلوبة خارجيًا.
7. لا تجعل الروابط والأزرار بلا وظيفة: إما نفّذ التفاعل، أو عطّل العنصر بوضوح مع بيان أنه قيد التطوير، ولا تستخدم نجاحًا وهميًا.

## 3) المكدس التقني المفضل

استخدم إصدارات مستقرة ومتوافقة مثبتة فعليًا في ملفات المشروع، مع تجنب تبني تقنيات قديمة لمجرد معرفتك بها:

* Frontend: **Next.js App Router + TypeScript + Tailwind CSS + shadcn/ui أو Radix UI + Lucide Icons**؛ مكتبة رسوم بيانية مناسبة؛ `next-intl` أو بديل مدعوم للعربية RTL والإنجليزية LTR؛ دعم الوضع الداكن افتراضيًا والفاتح.
* Backend: **Python 3.12+ + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic**.
* Database: **PostgreSQL 15+**. قواعد البيانات الوصفية والعلاقات فقط؛ لا تحفظ أحجام MRI في حقول ثنائية ضخمة.
* File Storage: **MinIO متوافق مع S3 محليًا** مع دعم التخزين الخاص وملفات NIfTI `.nii/.nii.gz` والأقنعة وملفات النتائج والتقارير.
* Background Jobs: **Redis + Celery** للاستدلال والمعالجة الثقيلة؛ حالات مهام واضحة وتعامل مع الفشل وإعادة المحاولة.
* Medical Viewer: **NiiVue** في الويب لعرض NIfTI والصور والأقنعة متعددة المقاطع، باستيراد ديناميكي Client-side لتفادي مشاكل SSR. دعم DICOM عبر OHIF/Cornerstone3D **مرحلة لاحقة فقط** إذا احتاجته البيانات.
* AI: طبقة تكامل قابلة للحقن مع نماذج PyTorch/MONAI أو خدمة Python مستقلة. **لا تبدأ تدريب نموذج** ولا تدّعِ وجود ملف أوزان.
* 3D: ابدأ بقدرات مستعرض MRI والحجم المتاحة، ثم استخدم vtk.js عند الحاجة. لا تخلط مكتبات رسوم ثلاثية الأبعاد دون داعٍ.
* Quality: ESLint، TypeScript strict، Prettier، Pytest، Playwright أو اختبارات واجهة مناسبة، Docker Compose، .env.example، أوامر تشغيل موحدة.

هيكل مجلدات مقترح، عدّله عند الحاجة مع توضيح السبب:

```text
neurostroke-ai/
  apps/web/
  services/api/
  services/worker/
  infra/docker/
  packages/shared/        # اختياري للعقود المشتركة
  docs/
  tests/
  docker-compose.yml
  .env.example
  README.md
```

## 4) الهوية البصرية والابتكار المطلوب

**لا تصنع Dashboard طبية عامة مكررة.** أنشئ تجربة أصلية تسمى **Stroke Intelligence Workspace**: الصور في المركز، الأدلة والمقارنات حولها، وأدوات بحثية تظهر بحسب السياق. استلهم روح المرجع البصري المرفق دون نسخ تخطيطه حرفيًا، وحوّل التصميم إلى عناصر HTML/CSS/React حقيقية.

* طابع: Premium Medical Research / Dark-first / هادئ ودقيق، قابل للعمل لساعات.
* Palette إرشادية: Navy `#101827`، Blue `#2563EB`، Teal `#14B8A6`، Lesion amber `#F59E0B`، مع درجات محايدة مناسبة. الأحمر/البرتقالي للطبقات الطبية التحليلية فقط عند الحاجة ولا يغيّر الصورة الطبية الأصلية.
* Desktop-first بعرض تقريبي 1440–1920px، مع استجابة معقولة للهواتف واللوحيات؛ مستعرض MRI المتقدم يبيّن بوضوح أن تجربة المكتب أفضل.
* دعم كامل **للعربية RTL والإنجليزية LTR**، بخطوط مناسبة وترجمة حقيقية، مع بقاء إحداثيات التصوير ومحاور الصور واتجاهات L/R صحيحة بصرف النظر عن اتجاه اللغة.
* القائمة الجانبية تتضمن: Workspace, Studies, Datasets, Models, Experiments, Research Lab, Annotations, Comparisons, Reports, Administration.
* شريط سير العمل: Load & Review → Preprocessing → AI Prediction → Exploration → Human Review → Report، مع حالة فعلية لكل خطوة.
* حركات صغيرة مدروسة وليست مزعجة، Skeletons وEmpty states ورسائل أخطاء مفهومة، دعم اختصارات لوحة المفاتيح المناسبة، تلميحات الأدوات، إظهار مصدر كل قيمة (Measured / Model Output / Reference / Demo).
* لوحة تحكم واقعية: الفحوص والمشاريع والمراجعات والمهام؛ لا تستخدم أرقاماً عشوائية دون وسم Demo.

## 5) الابتكارات الأساسية — نفّذها كمنتجات داخل المنصة

**A. StrokeLens — الاستكشاف المتزامن للإصابة (P0/P1)**
* تحميل الفحص المدعوم، اختيار تسلسل DWI/ADC/FLAIR إن وُجد، التنقل بين المقاطع Axial/Sagittal/Coronal وفق إمكانيات الصيغ والمحاذاة.
* إظهار/إخفاء القناع، التحكم في شفافيته ولونه، Zoom/Pan، أداة مقارنة Original vs Prediction مع slider، انتخاب منطقة آفة وربط موضعها بالمشاهد المتزامنة.
* اكتب نظام تحويل إحداثيات يحترم affine, voxel spacing, orientation؛ لا تعكس اليمين واليسار بسبب واجهة RTL. إن كانت التسلسلات غير محاذاة، حذّر المستخدم ولا توحِ بتطابق غير موجود.
* إن لم تتوفر ملفات حقيقية، وفر Demo ظاهر التسمية بمصدر عينات آمنة/اصطناعية، ولا تعتبر صورة التصميم الطبية بديلاً عن بيانات NIfTI حقيقية.

**B. Lesion DNA — البصمة الرقمية للآفة (P1)**
* حساب حجم الآفة من mask وvoxel spacing، عدد المكونات المتصلة، bounding box، centroid، الامتداد الحجمي وبعض الخصائص الهندسية الموثقة.
* اعرض Shape Profile وSlice Distribution و3D lesion preview. لا تعرض مسميات تشريحية دقيقة إلا إذا توفرت أطالس ومحاذاة مرجعية موثوقة.
* سجل إصدار mask والمعالجة وطريقة الحساب ليصبح كل قياس قابلاً لإعادة الإنتاج. يجب ألا تكون مقاييس المحيط/السطح مضللة في صور غير متجانسة الدقة.

**C. TrustMap — خريطة عدم اليقين (P2/مشروط)**
* فعّلها فقط عند وجود probability maps أو طريقة تقييم عدم يقين موثقة من فريق AI. لا تستنتج «ثقة طبية» من binary mask أو احتمالات غير معايرة.
* عند عدم توفرها، اعرض Not Available وسبب الغياب دون اختلاق ألوان أو نسب.

**D. Model Challenge Lab — اختبار المتانة (P1)**
* اختبارات بحثية مثل Gaussian noise، تغييرات شدة الصورة، وإعادة أخذ العينات؛ مع بارامترات واضحة وseed محفوظة.
* تشغيل النموذج على الأصل والنسخة المعدلة، ثم مقارنة masks بعد التحقق من تطابق الإحداثيات أو إعادة المحاذاة الصحيحة؛ إظهار اختلاف Dice بين التنبؤات، الفروقات الحجمية، ومناطق عدم الاتفاق.
* هذه **اختبارات متانة**، وليست محاكاة لمسار تطور السكتة أو إثباتًا لجودة النموذج سريريًا.

**E. Human × AI — المراجعة التعاونية (P1)**
* تحرير قناع نسخة مراجعة مع أدوات رسم/مسح مناسبة، Undo/Redo، حفظ draft، إرسال Review، قبول/رفض، سبب قرار المراجع، وتاريخ الإصدارات دون تعديل الأصل.
* أدوار Reviewer/Annotator وصلاحيات حقيقية مع audit log.
* تسجيل زمن المراجعة ومقارنة العمل اليدوي والعمل بمساعدة الذكاء الاصطناعي لأغراض دراسة بشرية مصرح بها؛ لا تفترض أنها حسّنت الأداء قبل الاختبار.

**F. NeuroReplay — إعادة استكشاف سير المعالجة (P2)**
* Timeline للأحداث الواقعية: file validation, preprocessing, selected model version, inference, prediction storage, review, evaluation/report.
* لا تدّعِ كشف reasoning داخلي للنموذج. اعرض فقط الأحداث والمعلمات المسجلة بالفعل.

## 6) بقية الأنظمة المطلوبة

1. **Authentication + RBAC**: أدوار Admin / ML Engineer / Researcher / Annotator / Reviewer / Viewer، وصلاحيات خادم فعلية، متعددة المشاريع، وسجلات تدقيق.
2. **Datasets**: مصادر البيانات، التراخيص والأذونات، بيانات مجهولة الهوية، ملفات وتعيينات DWI/ADC/FLAIR، مجموعات train/val/test ثابتة على مستوى subject، snapshots وحماية من تسرّب عينات بين التقسيمات.
3. **Studies**: رفع آمن، التحقق من الملفات وحجمها، التمييز بين التسلسلات، فحص geometry، حالة الجودة، شاشة التفاصيل وسجل الفحوص.
4. **Processing**: تتبع خطوات الجودة والتطبيع والمحاذاة، مع عدم تنفيذ معالجة تختلف عما يتطلبه النموذج دون تسجيل.
5. **AI Inference**: مهمة غير متزامنة statuses queued/validating/preprocessing/running/postprocessing/completed/failed؛ واجهة إعادة المحاولة والمعالجة بالأخطاء.
6. **Model Registry**: نماذج وإصداراتها ومدخلاتها وطرق preprocessing والوزن والتقييم وحالة الاعتماد البحثي، وتاريخ الشفرة والبيانات عند توفرها.
7. **Experiments + Evaluation**: تشغيل تجارب على snapshot ثابت، حساب Dice وIoU وPrecision/Recall وHD95 وlesion-wise metrics عند صلاحية البيانات؛ التعامل صراحة مع empty masks وvoxel alignment. لا تحسب مقياسًا بلا ground truth.
8. **Comparison**: مقارنة نموذجين على الفحص نفسه، ومقارنة زمنية لحالة واحدة **فقط** عندما تتوفر فحوص متابعة ومحاذاة صحيحة؛ لا تسمّ مقارنة صورتين مختلفتين دليلًا على تحسن الحالة.
9. **Reports**: PDF عربي/إنجليزي يحتوي study code، model version، الصور المصرح بها، مصادر القياس والتحذيرات الطبية، وشعار Research Use Only.
10. **Administration**: المستخدمون والمشاريع والصلاحيات وإدارة التخزين وسجلات المراجعة والأخطاء.

## 7) الصفحات والمسارات المطلوبة

```text
/                         Public Landing (research use only)
/login                    Login
/dashboard                Research overview
/studies                  Studies list
/studies/new              Upload and inspect MRI
/studies/[id]             Study overview
/workspace/[studyId]      Stroke Intelligence Workspace / StrokeLens
/workspace/[studyId]/3d   3D viewer + Lesion DNA
/datasets                 Dataset manager
/models                   Model registry
/models/[id]              Model details/versions
/experiments              Experiments
/lab/challenge            Model Challenge Lab
/lab/evaluations          Performance analytics
/annotations              Review queue
/annotations/[id]         Human × AI review editor
/comparisons              Scan/model comparison
/reports                  Export and history
/admin                    Users/projects/audit
/settings                 Locale, theme, account
```

استخدم route groups عند الحاجة دون تغيير تجربة المسار الظاهر. لكل صفحة Loading/Empty/Error/Unauthorized states ولا تترك روابط ميتة.

## 8) قاعدة البيانات والملفات

* افحص ملف SQL المرفق إن وجد؛ يحتوي أساسًا على الجداول: users, projects, project_memberships, storage_assets, data_sources, datasets, subjects, studies, image_series, dataset_cases, dataset_snapshots, image_quality_checks, preprocessing_runs, preprocessing_outputs, annotations, annotation_versions, annotation_reviews, models, model_versions, experiments, experiment_runs, inference_jobs, predictions, evaluations, comparison_sessions, reports, audit_logs.
* تعامل معه كـ **schema proposal** وليس أمرًا يُطبّق دون تدقيق. راجع قيود FK وتطابق `project_id` وعزل بيانات المشاريع، ثم حوّله إلى Alembic migrations نظيفة؛ **لا تطبق إنشاء الجداول من SQL وAlembic معًا**.
* أضف الجداول اللازمة وظيفيًا للبصمات الرقمية، الاختبارات المضبوطة والمتغيرات الناتجة، ودليل مصدر كل قياس، وTimeline، بشرط ألا تكرر بيانات يمكن اشتقاقها ببساطة.
* مفاتيح التخزين ليست public URLs. أصدر signed URLs قصيرة الأجل بعد authorization، ولا تخزنها كروابط دائمة في القاعدة.
* حافظ على versioning للأقنعة والتقييمات، وtimestamps، وindices، وtransactions، وسياسات حذف/أرشفة واضحة.
* استخدم عينات Demo **مجهولة وغير حقيقية** في Seed فقط مع وسمها الصريح. لا تستخدم بيانات شخصية سريرية خام.

## 9) عقد الدمج مع فريق النموذج (AI Adapter Contract)

نفّذ واجهة تجريد `InferenceAdapter` بنسختين:
* `MockInferenceAdapter`: يسهّل إكمال الموقع واختبار الواجهات مع وسم Demo واضح، دون تمويه أن نتيجة آتية من نموذج فعلي.
* `RealModelAdapter`: جاهز للتوصيل بخدمة نموذج حقيقي أو Worker محلي، ويتحقق من تسلسلات النموذج المطلوبة، الصيغ، affine، spacing، وmetadata.

الحد الأدنى للـAPI:

```http
POST /api/v1/studies
POST /api/v1/uploads/init
POST /api/v1/uploads/complete
GET  /api/v1/studies/{id}
GET  /api/v1/studies/{id}/viewer-manifest
POST /api/v1/inference-jobs
GET  /api/v1/inference-jobs/{id}
GET  /api/v1/predictions/{id}
POST /api/v1/annotations
POST /api/v1/annotations/{id}/versions
POST /api/v1/annotation-versions/{id}/reviews
POST /api/v1/experiment-runs
GET  /api/v1/evaluations/{id}
POST /api/v1/reports
```

مثال الاستجابة بعد اكتمال تحليل حقيقي:

```json
{
  "job_id": "uuid",
  "study_id": "uuid",
  "status": "completed",
  "model_version": "1.0.0",
  "input_sequences": ["DWI", "ADC", "FLAIR"],
  "result": {
    "mask_asset_id": "uuid",
    "probability_asset_id": null,
    "lesion_volume_ml": null,
    "lesion_count": null
  },
  "warnings": [],
  "research_use_only": true
}
```

تعني `null` أن الحساب غير متوفر/لم يُجرَ، ولا تعني عدم وجود آفة. لا تخترع إحداثيات أو احتمالات من فراغ. وثق في `docs/MODEL_INTEGRATION.md` بيانات التسلسل، pre/post-processing، axis/order، التحويلات المكانية، نوع القناع، حالات الفشل، وحدود الاستدلال بحيث يستطيع زملائي تنفيذ النموذج وفق العقد.

## 10) الأمن، الخصوصية، والجودة البحثية

* Research Use Only ظاهر بوضوح في التحليل والتصدير؛ لا تخلق توصيات علاجية.
* لا تنشر بيانات الفحوص علنًا، وفعل المصادقة والتفويض على جميع عمليات الوصول، وطبّق قيود الوصول على مستوى المشروع حتى في downloads وsigned URLs.
* تدقيق اسم الملفات والمسارات والحجم والصيغة وmagic bytes قدر الإمكان؛ منع path traversal، وحماية رفع الأرشيف إن استُخدم، ومعالجة الملفات بصورة غير موثوقة.
* تحقق من إزالة معلومات التعريف الحساسة من بيانات DICOM وملفات metadata قبل قبول أي بيانات واقعية. لا تفترض أن إخفاء الاسم الظاهر يكفي.
* أسرار الدخول في `.env`، و`.env.example` بدون قيم سرية؛ لا تُدرج credentials في الشفرة أو لقطات الشاشة.
* Rate limiting على endpoints المكلفة، حدود رفع قابلة للضبط، timeouts، structured logs بلا أسرار/بيانات شخصية، health checks.
* لا تقدم أرقامًا أو إحصائيات على أنها مقاييس علمية دون Ground Truth وإجراءات تقييم موثقة.
* استخدم migrations وseed idempotent قدر الإمكان، وREADME قابل للتكرار على Windows مع Docker Desktop؛ لا تفترض وجود GPU محلي.

## 11) المطلوب تنفيذه الآن — الأولوية العملية

**المرحلة صفر: الفحص والتأسيس**
- اقرأ ما يوجد بالمستودع والمرجع البصري وSQL إن توافرا.
- اكتب `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/MODEL_INTEGRATION.md` بنسخ موجزة مفيدة.
- أنشئ monorepo قابلًا للتشغيل مع Docker Compose لـPostgreSQL وRedis وMinIO وAPI وWorker والويب حسب الإمكان؛ إعداد متغيرات البيئة.
- أنشئ migrations آمنة للجزء الأساسي من البيانات والـauth/RBAC.

**المرحلة الأولى: أول نسخة تفاعلية قابلة للعرض (نفذها مباشرة)**
- بناء Design System: sidebar, header, breadcrumbs, workflow bar, theme toggle, locale toggle, forms, tables, cards, dialogs, notifications, loading/error states.
- بناء Landing وLogin/Demo sign-in والـDashboard وصفحات Studies وNew Analysis و`/workspace/[studyId]` مع تنقل يعمل.
- بناء Stroke Intelligence Workspace فعلي: مساحة MRI center stage، شريط تسلسلات، اختيار panels، إظهار/إخفاء طبقة آفة Demo، opacity slider، مقارنة before/after، أدوات تكبير/تنقل حين تتوفر عينة صالحة، ومساحات Lesion DNA / Model Challenge / Human×AI بأوضاع واقعية.
- ربط البيانات بالـAPI حيث أمكن. إذا لا تتوفر صورة NIfTI حقيقية، وفر placeholder ملائم ورسالة واضحة، ويمكن استخدام fixture اختبارية غير سريرية مع وسمها، ولا تخدع المستخدم بأن PNG التصميم هو فحص قابل للتحليل.
- بناء Upload UI والخطوات وBackend validate/record/storage، وإنشاء job تجريبي صريح، مع Polling للحالة وعرض النتائج دون توهّم AI حقيقي.
- أضف اختبارات أساسية وعالج مشاكل TypeScript وbuild وشغّل التطبيق محليًا.

**المرحلة الثانية: التكامل البحثي الأساسي**
- NIfTI viewer بالمقاطع والمحاور والـmask overlay بعد التأكد من geometry.
- Registry + model adapter + asynchronous inference workflow + Prediction persistence.
- Dataset Manager + QC + Annotation Versions + Evaluation metrics موثوقة.

**المرحلة الثالثة: عوامل التميز**
- Lesion DNA الحقيقي والحسابات الهندسية ووثائق مصدرها.
- Model Challenge Lab متعدد الاختبارات المسجلة والقابلة للتكرار.
- Human×AI annotation/review مع audit.
- تقارير بحثية ومقارنة النماذج.

**المرحلة الرابعة: التوسع والإنهاء**
- 3D volume / lesion visualization محسّنة.
- TrustMap عند توفر probability/uncertainty data فقط.
- NeuroReplay والأدوات المتقدمة ومقارنة زمنية مُتحقق منها.
- اختبارات أمن/أداء وتوثيق وتجهيز بيئة عرض للمناقشة.

## 12) معايير القبول

لن تُعد النسخة الأولى مكتملة حتى:
1. يستطيع المستخدم تشغيل الواجهة على localhost عبر خطوات README واضحة.
2. توجد صفحات رئيسية حقيقية متصلة وروابطها تعمل في الاتجاهين RTL/LTR.
3. تعمل تجربة Demo بصورة تفاعلية، مع **وسم صريح** بأنها غير طبية وغير ناتجة عن نموذج.
4. API يستقبل إنشاء دراسة وطلب تحليل ويعيد IDs وحالات صالحة، ويظهر خطأ واضح عند بيانات غير مدعومة.
5. تحفظ البيانات الوصفية في PostgreSQL، والملفات في مخزن خاص منفصل.
6. لا يتيح مستخدم من مشروع الوصول إلى ملفات أو دراسات مشروع آخر عبر API.
7. توجد migrations وtests أساسية وأوامر lint/build/test ناجحة، أو توثيق صريح لأي عائق بيئي.
8. تُوثق حدود المرحلة وما ينتظر فعليًا من فريق AI.

## 13) طريقة تقرير العمل

بعد البدء، أعطني ملخصًا موجزًا يتضمن:
- ما الذي فحصته من الملفات وما الذي كان موجودًا.
- الملفات والمجلدات التي أُنشئت/عُدلت.
- وظائف تعمل بالفعل مقابل وظائف Demo وقيد التطوير.
- الأوامر التي نفذتها ونتائجها، وأي اختبارات فشلت وأسبابها.
- خطوات تشغيل دقيقة على Windows/Docker.
- أهم خطوة برمجية تالية، دون تكرار الخطة كاملة.

**ابدأ الآن. افحص المستودع أولًا، ثم أسّس المشروع ونفّذ المرحلة صفر والمرحلة الأولى بأكبر قدر ممكن. لا تتوقف عند التخطيط أو طلب تأكيد روتيني. الأولوية لمشروع يعمل ويمكن تطويره تدريجيًا، مع الحفاظ على هوية تصميمية أصلية ودقة علمية صارمة.**
