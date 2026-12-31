# Powerful Download - translations. المفتاح هو النص العربي.
import json, os

LANGS = {"ar": "العربية", "en": "English", "no": "Norsk", "fr": "Français",
         "de": "Deutsch", "es": "Español", "tr": "Türkçe"}
ORDER = ("en", "no", "fr", "de", "es", "tr")

TABLE = """
إضافة ملف تورنت|Add torrent file|Legg til torrentfil|Ajouter un fichier torrent|Torrent-Datei hinzufügen|Añadir archivo torrent|Torrent dosyası ekle
جارٍ تنزيل أداة التورنت…|Downloading the torrent tool…|Laster ned torrentverktøyet…|Téléchargement de l'outil torrent…|Torrent-Werkzeug wird geladen…|Descargando la herramienta torrent…|Torrent aracı indiriliyor…
جارٍ البحث عن مصادر…|Looking for peers…|Søker etter kilder…|Recherche de sources…|Quellen werden gesucht…|Buscando fuentes…|Kaynaklar aranıyor…
تعذر تشغيل أداة التورنت|Could not start the torrent tool|Kunne ikke starte torrentverktøyet|Impossible de lancer l'outil torrent|Torrent-Werkzeug konnte nicht gestartet werden|No se pudo iniciar la herramienta torrent|Torrent aracı başlatılamadı
رابط magnet غير صالح|Invalid magnet link|Ugyldig magnetlenke|Lien magnet non valide|Ungültiger Magnet-Link|Enlace magnet no válido|Geçersiz magnet bağlantısı
الرابط يجب أن يبدأ بـ http أو https أو magnet|The link must start with http, https or magnet|Lenken må starte med http, https eller magnet|Le lien doit commencer par http, https ou magnet|Der Link muss mit http, https oder magnet beginnen|El enlace debe empezar por http, https o magnet|Bağlantı http, https veya magnet ile başlamalı
هذا التورنت قيد التحميل بالفعل|This torrent is already downloading|Denne torrenten lastes allerede ned|Ce torrent est déjà en cours de téléchargement|Dieser Torrent wird bereits geladen|Este torrent ya se está descargando|Bu torrent zaten indiriliyor
تأكيد الحذف|Confirm delete|Bekreft sletting|Confirmer la suppression|Löschen bestätigen|Confirmar eliminación|Silmeyi onayla
حذف المحدد من القائمة؟|Remove the selected items from the list?|Fjerne de valgte fra listen?|Retirer la sélection de la liste ?|Auswahl aus der Liste entfernen?|¿Quitar la selección de la lista?|Seçilenler listeden kaldırılsın mı?
حذف الملفات من القرص أيضاً|Also delete the files from disk|Slett også filene fra disken|Supprimer aussi les fichiers du disque|Dateien auch vom Datenträger löschen|Eliminar también los archivos del disco|Dosyaları diskten de sil
عدم إظهار هذه النافذة ثانية|Do not show this window again|Ikke vis dette vinduet igjen|Ne plus afficher cette fenêtre|Dieses Fenster nicht mehr anzeigen|No volver a mostrar esta ventana|Bu pencereyi bir daha gösterme
تأكيد قبل الحذف|Confirm before deleting|Bekreft før sletting|Confirmer avant de supprimer|Vor dem Löschen bestätigen|Confirmar antes de eliminar|Silmeden önce onayla
⚠ هذا الملف محمل سابقاً|⚠ This file was already downloaded|⚠ Denne filen er allerede lastet ned|⚠ Ce fichier a déjà été téléchargé|⚠ Diese Datei wurde bereits heruntergeladen|⚠ Este archivo ya se descargó|⚠ Bu dosya daha önce indirildi
سحب وإفلات الملف|Drag and drop the file|Dra og slipp filen|Glisser-déposer le fichier|Datei ziehen und ablegen|Arrastrar y soltar el archivo|Dosyayı sürükle bırak
Powerful Download - مدير التحميل|Powerful Download - Download Manager|Powerful Download - Nedlastingsbehandler|Powerful Download - Gestionnaire de téléchargements|Powerful Download - Download-Manager|Powerful Download - Gestor de descargas|Powerful Download - İndirme Yöneticisi
تحديث الآن؟ سيُغلق البرنامج لبدء التثبيت.|Update now? The program will close to start the installation.|Oppdatere nå? Programmet lukkes for å starte installasjonen.|Mettre à jour maintenant ? Le programme se fermera pour lancer l'installation.|Jetzt aktualisieren? Das Programm wird geschlossen, um die Installation zu starten.|¿Actualizar ahora? El programa se cerrará para iniciar la instalación.|Şimdi güncellensin mi? Kurulumu başlatmak için program kapanacak.
تحديث البرنامج|Program update|Programoppdatering|Mise à jour du programme|Programmaktualisierung|Actualización del programa|Program güncellemesi
جاري تنزيل التحديث|Downloading the update|Laster ned oppdateringen|Téléchargement de la mise à jour|Update wird heruntergeladen|Descargando la actualización|Güncelleme indiriliyor
تعذر تنزيل التحديث. حاول لاحقاً أو نزّله من صفحة الإصدارات.|Could not download the update. Try later or get it from the Releases page.|Kunne ikke laste ned oppdateringen. Prøv senere eller hent den fra Releases-siden.|Impossible de télécharger la mise à jour. Réessayez plus tard ou prenez-la sur la page Releases.|Update konnte nicht geladen werden. Später erneut versuchen oder von der Releases-Seite laden.|No se pudo descargar la actualización. Inténtelo luego o descárguela desde Releases.|Güncelleme indirilemedi. Sonra deneyin veya Releases sayfasından indirin.
المهام|Tasks|Oppgaver|Tâches|Aufgaben|Tareas|Görevler
ملف|File|Fil|Fichier|Datei|Archivo|Dosya
التحميل|Downloads|Nedlastinger|Téléchargements|Downloads|Descargas|İndirmeler
عرض|View|Vis|Affichage|Ansicht|Ver|Görünüm
إعدادات|Settings|Innstillinger|Paramètres|Einstellungen|Ajustes|Ayarlar
مساعدة|Help|Hjelp|Aide|Hilfe|Ayuda|Yardım
إضافة رابط|Add URL|Legg til URL|Ajouter une URL|URL hinzufügen|Añadir URL|URL ekle
إضافة فيديو|Add video|Legg til video|Ajouter une vidéo|Video hinzufügen|Añadir vídeo|Video ekle
إضافة تحميل جماعي|Add batch download|Legg til serienedlasting|Ajouter un lot|Stapel-Download|Descarga por lotes|Toplu indirme ekle
إضافة من الحافظة|Add from clipboard|Legg til fra utklippstavlen|Ajouter depuis le presse-papiers|Aus Zwischenablage|Añadir del portapapeles|Panodan ekle
التقاط روابط من صفحة|Grab links from a page|Hent lenker fra en side|Extraire les liens d'une page|Links einer Seite erfassen|Capturar enlaces de una página|Sayfadan bağlantıları al
استيراد روابط|Import links|Importer lenker|Importer des liens|Links importieren|Importar enlaces|Bağlantıları içe aktar
تصدير الروابط|Export links|Eksporter lenker|Exporter les liens|Links exportieren|Exportar enlaces|Bağlantıları dışa aktar
خروج|Exit|Avslutt|Quitter|Beenden|Salir|Çıkış
فتح الملف|Open file|Åpne fil|Ouvrir le fichier|Datei öffnen|Abrir archivo|Dosyayı aç
فتح المجلد|Open folder|Åpne mappe|Ouvrir le dossier|Ordner öffnen|Abrir carpeta|Klasörü aç
نقل / إعادة تسمية|Move / rename|Flytt / gi nytt navn|Déplacer / renommer|Verschieben / umbenennen|Mover / renombrar|Taşı / yeniden adlandır
خصائص|Properties|Egenskaper|Propriétés|Eigenschaften|Propiedades|Özellikler
نسخ الرابط|Copy link|Kopier lenke|Copier le lien|Link kopieren|Copiar enlace|Bağlantıyı kopyala
إعادة التحميل|Redownload|Last ned på nytt|Retélécharger|Erneut laden|Volver a descargar|Yeniden indir
حذف|Delete|Slett|Supprimer|Löschen|Eliminar|Sil
حذف مع الملف|Delete with file|Slett med filen|Supprimer avec le fichier|Mit Datei löschen|Eliminar con archivo|Dosyayla sil
استئناف|Resume|Fortsett|Reprendre|Fortsetzen|Reanudar|Sürdür
إيقاف|Stop|Stopp|Arrêter|Anhalten|Detener|Durdur
إيقاف الكل|Stop all|Stopp alle|Tout arrêter|Alle anhalten|Detener todo|Tümünü durdur
بدء الكل|Start all|Start alle|Tout démarrer|Alle starten|Iniciar todo|Tümünü başlat
حذف المكتمل|Clear completed|Fjern fullførte|Retirer les terminés|Fertige entfernen|Quitar completados|Bitenleri kaldır
بحث|Find|Søk|Rechercher|Suchen|Buscar|Ara
بحث عن التالي|Find next|Søk neste|Suivant|Weitersuchen|Buscar siguiente|Sonrakini bul
الجدولة|Schedule|Tidsplan|Planification|Zeitplan|Programación|Zamanlama
محدد السرعة|Speed limiter|Hastighetsgrense|Limiteur de vitesse|Tempolimit|Límite de velocidad|Hız sınırlayıcı
بلا حد|Unlimited|Ubegrenset|Illimité|Unbegrenzt|Sin límite|Sınırsız
الخيارات|Options|Alternativer|Options|Optionen|Opciones|Seçenekler
إيقاف تشغيل الجهاز عند الاكتمال|Shut down when finished|Slå av når ferdig|Éteindre à la fin|Nach Abschluss herunterfahren|Apagar al terminar|Bitince bilgisayarı kapat
إظهار التصنيفات|Show categories|Vis kategorier|Afficher les catégories|Kategorien anzeigen|Mostrar categorías|Kategorileri göster
ترتيب الملفات|Sort files|Sorter filer|Trier les fichiers|Dateien sortieren|Ordenar archivos|Dosyaları sırala
شريط الأدوات|Toolbar|Verktøylinje|Barre d'outils|Symbolleiste|Barra de herramientas|Araç çubuğu
أزرار كبيرة|Large buttons|Store knapper|Grands boutons|Große Schaltflächen|Botones grandes|Büyük düğmeler
أزرار صغيرة|Small buttons|Små knapper|Petits boutons|Kleine Schaltflächen|Botones pequeños|Küçük düğmeler
الخط|Font|Skrift|Police|Schriftart|Fuente|Yazı tipi
الوضع الداكن|Dark mode|Mørk modus|Mode sombre|Dunkelmodus|Modo oscuro|Koyu mod
اللغة|Language|Språk|Langue|Sprache|Idioma|Dil
التشغيل مع Windows|Start with Windows|Start med Windows|Démarrer avec Windows|Mit Windows starten|Iniciar con Windows|Windows ile başlat
نافذة اكتمال التنزيل|Completion window|Ferdigvindu|Fenêtre de fin|Abschlussfenster|Ventana de finalización|Tamamlanma penceresi
صوت عند الاكتمال|Sound when finished|Lyd når ferdig|Son à la fin|Ton bei Abschluss|Sonido al terminar|Bitince ses çal
مراقبة الحافظة|Watch clipboard|Overvåk utklippstavlen|Surveiller le presse-papiers|Zwischenablage überwachen|Vigilar portapapeles|Panoyu izle
فرز الملفات في مجلدات حسب النوع|Sort into folders by type|Sorter i mapper etter type|Classer par type dans des dossiers|Nach Typ in Ordner sortieren|Ordenar en carpetas por tipo|Türe göre klasörle
طريقة الاستخدام|How to use|Slik bruker du|Mode d'emploi|Anleitung|Cómo usar|Nasıl kullanılır
التحقق من التحديثات|Check for updates|Se etter oppdateringer|Rechercher des mises à jour|Nach Updates suchen|Buscar actualizaciones|Güncellemeleri denetle
حول البرنامج|About|Om|À propos|Über|Acerca de|Hakkında
الكل|All|Alle|Tous|Alle|Todos|Tümü
برامج|Programs|Programmer|Programmes|Programme|Programas|Programlar
مضغوطة|Archives|Arkiver|Archives|Archive|Comprimidos|Arşivler
مستندات|Documents|Dokumenter|Documents|Dokumente|Documentos|Belgeler
فيديو|Video|Video|Vidéo|Video|Vídeo|Video
صوت|Audio|Lyd|Audio|Audio|Audio|Ses
أخرى|Other|Andre|Autres|Sonstige|Otros|Diğer
غير مكتمل|Unfinished|Uferdige|Inachevés|Unfertig|Sin terminar|Bitmemiş
مكتمل|Finished|Fullførte|Terminés|Fertig|Terminados|Biten
الملف|File|Fil|Fichier|Datei|Archivo|Dosya
الحجم|Size|Størrelse|Taille|Größe|Tamaño|Boyut
التقدم|Progress|Fremdrift|Progression|Fortschritt|Progreso|İlerleme
السرعة|Speed|Hastighet|Vitesse|Tempo|Velocidad|Hız
الوقت المتبقي|Time left|Tid igjen|Temps restant|Restzeit|Tiempo restante|Kalan süre
الحالة|Status|Status|État|Status|Estado|Durum
تاريخ الإضافة|Added|Lagt til|Ajouté|Hinzugefügt|Añadido|Eklenme
في الانتظار|Queued|I kø|En attente|Wartet|En cola|Sırada
جارٍ جلب معلومات الفيديو…|Getting video info…|Henter videoinformasjon…|Récupération des infos vidéo…|Videoinfos werden geladen…|Obteniendo datos del vídeo…|Video bilgisi alınıyor…
معلومات ملف التحميل|Download file info|Filinformasjon|Infos du fichier|Dateiinfo|Información del archivo|Dosya bilgisi
الجودة|Quality|Kvalitet|Qualité|Qualität|Calidad|Kalite
الصيغة|Format|Format|Format|Format|Formato|Biçim
الحفظ باسم|Save as|Lagre som|Enregistrer sous|Speichern unter|Guardar como|Farklı kaydet
بدء التحميل|Start download|Start nedlasting|Démarrer|Download starten|Iniciar descarga|İndirmeyi başlat
التحميل لاحقاً|Download later|Last ned senere|Plus tard|Später laden|Descargar luego|Sonra indir
صوت فقط|Audio only|Kun lyd|Audio seul|Nur Audio|Solo audio|Yalnız ses
أفضل جودة|Best quality|Beste kvalitet|Meilleure qualité|Beste Qualität|Mejor calidad|En iyi kalite
حالة التحميل|Download status|Status|État|Status|Estado|Durum
عند الاكتمال|On completion|Ved fullføring|À la fin|Nach Abschluss|Al terminar|Bitince
حجم الملف|File size|Filstørrelse|Taille du fichier|Dateigröße|Tamaño del archivo|Dosya boyutu
المحمّل|Downloaded|Lastet ned|Téléchargé|Geladen|Descargado|İndirilen
معدل النقل|Transfer rate|Overføringshastighet|Débit|Übertragungsrate|Velocidad|Aktarım hızı
إمكانية الاستئناف|Resume capability|Kan gjenopptas|Reprise possible|Fortsetzbar|Reanudable|Devam edilebilir
نعم|Yes|Ja|Oui|Ja|Sí|Evet
لا|No|Nei|Non|Nein|No|Hayır
الحد الأقصى لكل التحميلات (KB/s)، و0 بلا حد|Limit for all downloads (KB/s), 0 = none|Grense for alle (KB/s), 0 = ingen|Limite globale (Ko/s), 0 = aucune|Limit für alle (KB/s), 0 = keines|Límite global (KB/s), 0 = sin límite|Tüm indirmeler için sınır (KB/s), 0 = yok
تطبيق|Apply|Bruk|Appliquer|Anwenden|Aplicar|Uygula
للفيديو: يسري بعد الإيقاف ثم الاستئناف|Video: applies after pause and resume|Video: gjelder etter pause og fortsett|Vidéo : après pause puis reprise|Video: nach Pause und Fortsetzen|Vídeo: tras pausar y reanudar|Video: duraklatıp devam edince
إظهار هذه النافذة عند بدء التحميل|Show this window when a download starts|Vis dette vinduet ved start|Afficher au démarrage|Beim Start anzeigen|Mostrar al iniciar|Başlarken bu pencereyi göster
إظهار التفاصيل|Show details|Vis detaljer|Afficher les détails|Details anzeigen|Mostrar detalles|Ayrıntıları göster
إخفاء التفاصيل|Hide details|Skjul detaljer|Masquer les détails|Details ausblenden|Ocultar detalles|Ayrıntıları gizle
إغلاق النافذة|Close window|Lukk vindu|Fermer la fenêtre|Fenster schließen|Cerrar ventana|Pencereyi kapat
أجزاء الملف وحالة كل اتصال|File segments and connections|Deler og tilkoblinger|Segments et connexions|Segmente und Verbindungen|Segmentos y conexiones|Parçalar ve bağlantılar
معلومات|Info|Info|Info|Info|Info|Bilgi
الصورة|Video|Video|Vidéo|Video|Vídeo|Görüntü
الصوت|Audio|Lyd|Audio|Audio|Audio|Ses
يستقبل البيانات…|Receiving data…|Mottar data…|Réception…|Empfange Daten…|Recibiendo datos…|Veri alınıyor…
إلغاء التحميل|Cancel download|Avbryt nedlasting|Annuler le téléchargement|Download abbrechen|Cancelar descarga|İndirmeyi iptal et
إلغاء التحميل وحذف الملفات الناقصة؟|Cancel and delete partial files?|Avbryte og slette ufullstendige filer?|Annuler et supprimer les fichiers partiels ?|Abbrechen und Teildateien löschen?|¿Cancelar y borrar archivos parciales?|İptal edilip yarım dosyalar silinsin mi?
إضافة المتصفح|Browser extension|Nettleserutvidelse|Extension du navigateur|Browser-Erweiterung|Extensión del navegador|Tarayıcı eklentisi
أضف Powerful Download إلى متصفحك ليلتقط التحميلات. ثلاث خطوات مرة واحدة:|Add Powerful Download to your browser to catch downloads. Three steps, once:|Legg Powerful Download til i nettleseren for å fange nedlastinger. Tre trinn, én gang:|Ajoutez Powerful Download à votre navigateur. Trois étapes, une seule fois :|Powerful Download zum Browser hinzufügen. Drei Schritte, einmalig:|Añade Powerful Download a tu navegador. Tres pasos, una vez:|Powerful Download'yi tarayıcınıza ekleyin. Bir kez üç adım:
افتح صفحة الإضافات: اضغط الزر في الأسفل، ثم Ctrl+L ثم Ctrl+V ثم Enter|Open the extensions page: press the button below, then Ctrl+L, Ctrl+V, Enter|Åpne utvidelsessiden: trykk knappen nedenfor, så Ctrl+L, Ctrl+V, Enter|Ouvrez la page des extensions : bouton ci-dessous, puis Ctrl+L, Ctrl+V, Entrée|Erweiterungsseite öffnen: Knopf unten, dann Strg+L, Strg+V, Enter|Abre la página de extensiones: botón de abajo, luego Ctrl+L, Ctrl+V, Intro|Eklentiler sayfasını açın: alttaki düğme, sonra Ctrl+L, Ctrl+V, Enter
فعّل وضع المطوّر Developer mode|Turn on Developer mode|Slå på utviklermodus|Activez le mode développeur|Entwicklermodus einschalten|Activa el modo de desarrollador|Geliştirici modunu açın
اضغط Load unpacked، ثم الصق المسار واختر المجلد|Press Load unpacked, paste the path and select the folder|Trykk Load unpacked, lim inn banen og velg mappen|Cliquez sur Load unpacked, collez le chemin et choisissez le dossier|Load unpacked drücken, Pfad einfügen, Ordner wählen|Pulsa Load unpacked, pega la ruta y elige la carpeta|Load unpacked'e basın, yolu yapıştırın, klasörü seçin
فتح|Open|Åpne|Ouvrir|Öffnen|Abrir|Aç
لم أجد متصفحاً مدعوماً على هذا الجهاز|No supported browser found|Fant ingen støttet nettleser|Aucun navigateur pris en charge|Kein unterstützter Browser gefunden|No se encontró un navegador compatible|Desteklenen tarayıcı bulunamadı
نسخ مسار المجلد|Copy folder path|Kopier mappebanen|Copier le chemin du dossier|Ordnerpfad kopieren|Copiar ruta de la carpeta|Klasör yolunu kopyala
نُسخ مسار المجلد|Folder path copied|Mappebanen er kopiert|Chemin copié|Pfad kopiert|Ruta copiada|Yol kopyalandı
لم أجد مجلد الإضافة. أعد بناء البرنامج بملف build.bat|Extension folder missing. Rebuild with build.bat|Fant ikke mappen. Bygg på nytt med build.bat|Dossier introuvable. Reconstruisez avec build.bat|Ordner fehlt. Mit build.bat neu bauen|Falta la carpeta. Compila de nuevo con build.bat|Klasör yok. build.bat ile yeniden derleyin
نُسخ عنوان الصفحة، الصقه في شريط العنوان|Page address copied, paste it in the address bar|Adressen er kopiert, lim den inn i adressefeltet|Adresse copiée, collez-la dans la barre d'adresse|Adresse kopiert, in die Adressleiste einfügen|Dirección copiada, pégala en la barra|Adres kopyalandı, adres çubuğuna yapıştırın
في Firefox اختر Load Temporary Add-on ثم ملف manifest.json. تزول عند إغلاقه.|In Firefox choose Load Temporary Add-on, then manifest.json. It is removed on exit.|I Firefox velg Load Temporary Add-on, så manifest.json. Fjernes ved lukking.|Dans Firefox : Load Temporary Add-on puis manifest.json. Retiré à la fermeture.|In Firefox: Load Temporary Add-on, dann manifest.json. Verschwindet beim Beenden.|En Firefox elige Load Temporary Add-on y manifest.json. Se quita al cerrar.|Firefox'ta Load Temporary Add-on, sonra manifest.json. Kapatınca kaldırılır.
مجلد الإضافة (الخطوة 3)|Extension folder (step 3)|Utvidelsesmappe (trinn 3)|Dossier de l'extension (étape 3)|Erweiterungsordner (Schritt 3)|Carpeta de la extensión (paso 3)|Eklenti klasörü (adım 3)
النمط|Style|Stil|Style|Stil|Estilo|Stil
عادي|Regular|Vanlig|Normal|Normal|Normal|Normal
كل الخطوط|All fonts|Alle skrifter|Toutes les polices|Alle Schriften|Todas las fuentes|Tüm yazı tipleri
أضف البرنامج إلى متصفحك ليلتقط التحميلات، بثلاث خطوات|Add Powerful Download to your browser to catch downloads, in three steps|Legg Powerful Download til i nettleseren i tre trinn|Ajoutez Powerful Download à votre navigateur en trois étapes|Powerful Download in drei Schritten zum Browser hinzufügen|Añade Powerful Download a tu navegador en tres pasos|Powerful Download'yi tarayıcınıza üç adımda ekleyin
افتح صفحة الإضافات من الزر أدناه|Open the extensions page with the button below|Åpne utvidelsessiden med knappen nedenfor|Ouvrez la page des extensions avec le bouton|Erweiterungsseite mit dem Knopf unten öffnen|Abre la página de extensiones con el botón|Aşağıdaki düğmeyle eklentiler sayfasını açın
فعّل وضع المطوّر|Turn on Developer mode|Slå på utviklermodus|Activez le mode développeur|Entwicklermodus einschalten|Activa el modo de desarrollador|Geliştirici modunu açın
حمّل الإضافة واختر مجلدها|Load the extension and select its folder|Last inn utvidelsen og velg mappen|Chargez l'extension et choisissez son dossier|Erweiterung laden und Ordner wählen|Carga la extensión y elige su carpeta|Eklentiyi yükleyin ve klasörünü seçin
تثبيت البرنامج|Install program|Installer programmet|Installer le programme|Programm installieren|Instalar el programa|Programı kur
سيُثبَّت البرنامج تلقائياً في هذا المكان|The program will be installed here automatically|Programmet installeres automatisk her|Le programme sera installé ici|Das Programm wird hier installiert|El programa se instalará aquí|Program buraya kurulacak
إنشاء اختصار على سطح المكتب|Create a desktop shortcut|Lag snarvei på skrivebordet|Créer un raccourci sur le bureau|Desktop-Verknüpfung erstellen|Crear acceso directo en el escritorio|Masaüstü kısayolu oluştur
إضافة إلى قائمة ابدأ|Add to the Start menu|Legg til i Start-menyen|Ajouter au menu Démarrer|Zum Startmenü hinzufügen|Añadir al menú Inicio|Başlat menüsüne ekle
تثبيت|Install|Installer|Installer|Installieren|Instalar|Kur
ليس الآن|Not now|Ikke nå|Pas maintenant|Nicht jetzt|Ahora no|Şimdi değil
تعذر التثبيت. أغلق البرنامج ثم حاول مرة أخرى|Installation failed. Close the program and try again|Installasjonen mislyktes. Lukk programmet og prøv igjen|Échec de l'installation. Fermez le programme et réessayez|Installation fehlgeschlagen. Programm schließen und erneut versuchen|Error al instalar. Cierra el programa e inténtalo de nuevo|Kurulum başarısız. Programı kapatıp yeniden deneyin
ثُبّت البرنامج، لكن تعذر إنشاء الاختصار|Installed, but the shortcut could not be created|Installert, men snarveien kunne ikke lages|Installé, mais le raccourci a échoué|Installiert, aber die Verknüpfung schlug fehl|Instalado, pero falló el acceso directo|Kuruldu ama kısayol oluşturulamadı
جاري تثبيت البرنامج|Installing the program|Installerer programmet|Installation en cours|Programm wird installiert|Instalando el programa|Program kuruluyor
جاري نسخ ملفات البرنامج|Copying program files|Kopierer programfiler|Copie des fichiers|Programmdateien werden kopiert|Copiando archivos|Dosyalar kopyalanıyor
جاري إنشاء اختصار على سطح المكتب|Creating the desktop shortcut|Lager snarvei på skrivebordet|Création du raccourci bureau|Desktop-Verknüpfung wird erstellt|Creando acceso directo|Masaüstü kısayolu oluşturuluyor
جاري الإضافة إلى قائمة ابدأ|Adding to the Start menu|Legger til i Start-menyen|Ajout au menu Démarrer|Zum Startmenü wird hinzugefügt|Añadiendo al menú Inicio|Başlat menüsüne ekleniyor
اكتمل التثبيت|Installation complete|Installasjonen er fullført|Installation terminée|Installation abgeschlossen|Instalación completada|Kurulum tamamlandı
تعذر إنشاء أحد الاختصارات|A shortcut could not be created|En snarvei kunne ikke lages|Un raccourci n'a pas pu être créé|Eine Verknüpfung schlug fehl|No se pudo crear un acceso directo|Bir kısayol oluşturulamadı
البرنامج جاهز للاستخدام|The program is ready|Programmet er klart|Le programme est prêt|Das Programm ist bereit|El programa está listo|Program hazır
فتح البرنامج|Open the program|Åpne programmet|Ouvrir le programme|Programm öffnen|Abrir el programa|Programı aç
البرنامج مثبت بالفعل|The program is already installed|Programmet er allerede installert|Le programme est déjà installé|Das Programm ist bereits installiert|El programa ya está instalado|Program zaten kurulu
مكان التثبيت|Install location|Installasjonssted|Emplacement d'installation|Installationsort|Ubicación de instalación|Kurulum yeri
اختيار مجلد آخر|Choose another folder|Velg en annen mappe|Choisir un autre dossier|Anderen Ordner wählen|Elegir otra carpeta|Başka klasör seç
المسار التلقائي|Default location|Standardplassering|Emplacement par défaut|Standardort|Ubicación predeterminada|Varsayılan konum
تحديث|Update|Oppdater|Mettre à jour|Aktualisieren|Actualizar|Güncelle
فتح المثبت|Open installed|Åpne installert|Ouvrir l'installé|Installierte öffnen|Abrir instalado|Kurulu olanı aç
تعذر التثبيت. أغلق البرنامج ثم وافق على طلب Windows|Installation failed. Close the program, then accept the Windows prompt|Installasjonen mislyktes. Lukk programmet og godta Windows-spørsmålet|Échec. Fermez le programme puis acceptez la demande Windows|Fehlgeschlagen. Programm schließen und Windows-Abfrage bestätigen|Error. Cierra el programa y acepta el aviso de Windows|Başarısız. Programı kapatın ve Windows isteğini onaylayın
جارٍ التحميل|Downloading|Laster ned|Téléchargement|Lädt|Descargando|İndiriliyor
متوقف|Stopped|Stoppet|Arrêté|Angehalten|Detenido|Durduruldu
اكتمل|Done|Ferdig|Terminé|Fertig|Completado|Tamamlandı
خطأ|Error|Feil|Erreur|Fehler|Error|Hata
تنبيه|Warning|Advarsel|Avertissement|Warnung|Aviso|Uyarı
حفظ|Save|Lagre|Enregistrer|Speichern|Guardar|Kaydet
إلغاء|Cancel|Avbryt|Annuler|Abbrechen|Cancelar|İptal
الافتراضي|Default|Standard|Par défaut|Standard|Predeterminado|Varsayılan
استعراض|Browse|Bla gjennom|Parcourir|Durchsuchen|Examinar|Gözat
تجربة|Test|Test|Tester|Testen|Probar|Dene
مجلد الحفظ|Save folder|Lagringsmappe|Dossier d'enregistrement|Speicherordner|Carpeta de destino|Kayıt klasörü
الاتصالات لكل ملف (1-16)|Connections per file (1-16)|Tilkoblinger per fil (1-16)|Connexions par fichier (1-16)|Verbindungen pro Datei (1-16)|Conexiones por archivo (1-16)|Dosya başına bağlantı (1-16)
التحميلات المتزامنة (1-10)|Simultaneous downloads (1-10)|Samtidige nedlastinger (1-10)|Téléchargements simultanés (1-10)|Gleichzeitige Downloads (1-10)|Descargas simultáneas (1-10)|Eşzamanlı indirme (1-10)
حد السرعة KB/s (0 = بلا حد)|Speed limit KB/s (0 = none)|Fartsgrense KB/s (0 = ingen)|Limite KB/s (0 = aucune)|Limit KB/s (0 = keins)|Límite KB/s (0 = ninguno)|Hız sınırı KB/s (0 = yok)
بدء الكل عند (مثل 02:00)|Start all at (e.g. 02:00)|Start alle kl. (f.eks. 02:00)|Tout démarrer à (ex. 02:00)|Alle starten um (z. B. 02:00)|Iniciar todo a las (p. ej. 02:00)|Tümünü başlat (örn. 02:00)
إيقاف الكل عند (مثل 07:00)|Stop all at (e.g. 07:00)|Stopp alle kl. (f.eks. 07:00)|Tout arrêter à (ex. 07:00)|Alle anhalten um (z. B. 07:00)|Detener todo a las (p. ej. 07:00)|Tümünü durdur (örn. 07:00)
الجدولة (والبرنامج مفتوح)|Schedule (while the app runs)|Tidsplan (mens appen kjører)|Planification (application ouverte)|Zeitplan (bei laufender App)|Programación (con la app abierta)|Zamanlama (uygulama açıkken)
رابط الملف:|File URL:|Filens URL:|URL du fichier :|Datei-URL:|URL del archivo:|Dosya URL'si:
رابط صفحة الفيديو:|Video page URL:|URL til videosiden:|URL de la page vidéo :|URL der Videoseite:|URL de la página del vídeo:|Video sayfası URL'si:
الرابط|URL|URL|URL|URL|URL|URL
الرابط يجب أن يبدأ بـ http أو https|The URL must start with http or https|URL-en må begynne med http eller https|L'URL doit commencer par http ou https|Die URL muss mit http oder https beginnen|La URL debe empezar por http o https|URL http veya https ile başlamalı
قيمة غير صحيحة|Invalid value|Ugyldig verdi|Valeur non valide|Ungültiger Wert|Valor no válido|Geçersiz değer
حذف المحدد من القائمة؟ الملفات المكتملة تبقى.|Remove selected from the list? Finished files stay.|Fjerne valgte fra listen? Ferdige filer beholdes.|Retirer la sélection ? Les fichiers terminés restent.|Auswahl entfernen? Fertige Dateien bleiben.|¿Quitar de la lista? Los archivos terminados se conservan.|Seçilenler listeden kaldırılsın mı? Biten dosyalar kalır.
حذف الملف من القرص نهائياً؟|Permanently delete the file from disk?|Slette filen permanent fra disken?|Supprimer définitivement le fichier ?|Datei endgültig löschen?|¿Eliminar el archivo del disco?|Dosya diskten kalıcı olarak silinsin mi?
اكتمل التنزيل|Download complete|Nedlasting fullført|Téléchargement terminé|Download abgeschlossen|Descarga completa|İndirme tamamlandı
إغلاق|Close|Lukk|Fermer|Schließen|Cerrar|Kapat
سيُعاد تشغيل البرنامج لتطبيق اللغة|The app will restart to apply the language|Appen starter på nytt for å bytte språk|L'application va redémarrer pour changer de langue|Die App wird neu gestartet, um die Sprache zu ändern|La aplicación se reiniciará para cambiar el idioma|Dil için uygulama yeniden başlatılacak
الملفات|Files|Filer|Fichiers|Dateien|Archivos|Dosyalar
السرعة الكلية|Total speed|Total hastighet|Vitesse totale|Gesamttempo|Velocidad total|Toplam hız
✓ تمت إضافة التحميل إلى Powerful Download|✓ Added to Powerful Download|✓ Lagt til i Powerful Download|✓ Ajouté à Powerful Download|✓ Zu Powerful Download hinzugefügt|✓ Añadido a Powerful Download|✓ Powerful Download'a eklendi
رابط فيه نطاق مثل file[01-20].zip|URL with a range, e.g. file[01-20].zip|URL med område, f.eks. file[01-20].zip|URL avec plage, ex. file[01-20].zip|URL mit Bereich, z. B. file[01-20].zip|URL con rango, p. ej. file[01-20].zip|Aralıklı URL, örn. file[01-20].zip
رابط الصفحة:|Page URL:|Sidens URL:|URL de la page :|Seiten-URL:|URL de la página:|Sayfa URL'si:
تحميل المحدد|Download selected|Last ned valgte|Télécharger la sélection|Auswahl laden|Descargar selección|Seçileni indir
تحديد الكل|Select all|Velg alle|Tout sélectionner|Alle auswählen|Seleccionar todo|Tümünü seç
لم يُعثر على ملفات|No files found|Fant ingen filer|Aucun fichier trouvé|Keine Dateien gefunden|No se encontraron archivos|Dosya bulunamadı
عدد الروابط|Number of links|Antall lenker|Nombre de liens|Anzahl Links|Número de enlaces|Bağlantı sayısı
اسم الملف:|File name:|Filnavn:|Nom du fichier :|Dateiname:|Nombre del archivo:|Dosya adı:
إلغاء إيقاف التشغيل|Cancel shutdown|Avbryt avslåing|Annuler l'arrêt|Herunterfahren abbrechen|Cancelar apagado|Kapatmayı iptal et
سيتوقف الجهاز خلال 60 ثانية|The computer shuts down in 60 seconds|Maskinen slås av om 60 sekunder|Arrêt de l'ordinateur dans 60 secondes|Der Computer fährt in 60 Sekunden herunter|El equipo se apagará en 60 segundos|Bilgisayar 60 saniye içinde kapanacak
عام|General|Generelt|Général|Allgemein|General|Genel
أنواع الملفات|File types|Filtyper|Types de fichiers|Dateitypen|Tipos de archivo|Dosya türleri
حفظ إلى|Save to|Lagre i|Enregistrer dans|Speichern in|Guardar en|Kayıt yeri
التحميلات|Downloads|Nedlastinger|Téléchargements|Downloads|Descargas|İndirmeler
الاتصال|Connection|Tilkobling|Connexion|Verbindung|Conexión|Bağlantı
البروكسي|Proxy|Proxy|Proxy|Proxy|Proxy|Vekil sunucu
دخول المواقع|Site logins|Innlogging på nettsteder|Identifiants des sites|Website-Logins|Accesos a sitios|Site girişleri
الأصوات|Sounds|Lyder|Sons|Töne|Sonidos|Sesler
الأنواع التي تُلتقط تلقائياً من المتصفح|File types captured from the browser|Filtyper som fanges fra nettleseren|Types capturés depuis le navigateur|Vom Browser erfasste Typen|Tipos capturados del navegador|Tarayıcıdan yakalanan türler
مواقع لا يُلتقط منها (مثل *.example.com)|Sites never captured (e.g. *.example.com)|Nettsteder som ikke fanges (f.eks. *.example.com)|Sites exclus (ex. *.example.com)|Ausgeschlossene Seiten (z. B. *.example.com)|Sitios excluidos (p. ej. *.example.com)|Hariç siteler (örn. *.example.com)
مجلد خاص لكل تصنيف (فارغ = المجلد العام)|Folder per category (empty = save folder)|Mappe per kategori (tom = hovedmappen)|Dossier par catégorie (vide = dossier général)|Ordner je Kategorie (leer = Speicherordner)|Carpeta por categoría (vacío = general)|Kategori klasörü (boş = ana klasör)
عند إضافة رابط موجود|When the URL is already listed|Når URL-en finnes fra før|Si l'URL existe déjà|Wenn die URL schon vorhanden ist|Si la URL ya existe|URL zaten listedeyse
اسألني|Ask me|Spør meg|Demander|Nachfragen|Preguntar|Sor
أضفه مرة أخرى|Add it again|Legg til igjen|Ajouter à nouveau|Erneut hinzufügen|Añadir otra vez|Yine ekle
تجاهله|Ignore it|Ignorer|Ignorer|Ignorieren|Ignorar|Yoksay
هذا الرابط موجود في القائمة. أتضيفه مرة أخرى؟|This URL is already listed. Add it again?|URL-en finnes allerede. Legge til igjen?|Cette URL existe déjà. L'ajouter ?|URL bereits vorhanden. Erneut hinzufügen?|La URL ya está. ¿Añadirla otra vez?|Bu URL zaten var. Yine eklensin mi?
هوية المتصفح (User-Agent)|User-Agent|User-Agent|User-Agent|User-Agent|User-Agent|User-Agent
اتصالات خاصة بموقع (سطر لكل موقع: example.com=2)|Connections per site (one per line: example.com=2)|Tilkoblinger per nettsted (en per linje: example.com=2)|Connexions par site (une par ligne : example.com=2)|Verbindungen je Seite (je Zeile: example.com=2)|Conexiones por sitio (una por línea: example.com=2)|Siteye özel bağlantı (satır: example.com=2)
بدون بروكسي|No proxy|Ingen proxy|Sans proxy|Kein Proxy|Sin proxy|Vekil yok
إعدادات النظام|System settings|Systeminnstillinger|Paramètres système|Systemeinstellungen|Del sistema|Sistem ayarları
يدوياً|Manual|Manuelt|Manuel|Manuell|Manual|Elle
العنوان (http://host:port)|Address (http://host:port)|Adresse (http://host:port)|Adresse (http://host:port)|Adresse (http://host:port)|Dirección (http://host:port)|Adres (http://host:port)
اسم المستخدم|User name|Brukernavn|Nom d'utilisateur|Benutzername|Usuario|Kullanıcı adı
كلمة المرور|Password|Passord|Mot de passe|Passwort|Contraseña|Parola
الموقع|Site|Nettsted|Site|Seite|Sitio|Site
إضافة|Add|Legg til|Ajouter|Hinzufügen|Añadir|Ekle
صوت الاكتمال (ملف wav، فارغ = صوت Windows)|Finished sound (wav, empty = Windows sound)|Ferdiglyd (wav, tom = Windows-lyd)|Son de fin (wav, vide = son Windows)|Fertig-Ton (wav, leer = Windows-Ton)|Sonido final (wav, vacío = Windows)|Bitiş sesi (wav, boş = Windows)
صوت الخطأ (ملف wav)|Error sound (wav)|Feillyd (wav)|Son d'erreur (wav)|Fehlerton (wav)|Sonido de error (wav)|Hata sesi (wav)
نوع الخط|Font family|Skrifttype|Police|Schriftfamilie|Tipo de letra|Yazı ailesi
حجم الخط|Font size|Skriftstørrelse|Taille|Schriftgröße|Tamaño|Boyut
عريض|Bold|Fet|Gras|Fett|Negrita|Kalın
تغير الملف على الخادم، احذفه وأعد تحميله|File changed on the server; delete and download again|Filen er endret på serveren; slett og last ned på nytt|Fichier modifié sur le serveur ; retéléchargez-le|Datei auf dem Server geändert; neu laden|El archivo cambió en el servidor; descárgalo de nuevo|Dosya sunucuda değişti; silip yeniden indirin
انقطع الاتصال قبل اكتمال الملف|Connection lost before the file finished|Forbindelsen ble brutt før filen var ferdig|Connexion perdue avant la fin|Verbindung vor Abschluss getrennt|Conexión perdida antes de terminar|Dosya bitmeden bağlantı koptu
انقطع الاتصال|Connection lost|Forbindelsen ble brutt|Connexion perdue|Verbindung getrennt|Conexión perdida|Bağlantı koptu
يوجد ملف بالاسم نفسه|A file with the same name exists|En fil med samme navn finnes|Un fichier du même nom existe|Datei mit diesem Namen existiert|Ya existe un archivo con ese nombre|Aynı adlı dosya var
تعذرت قراءة القائمة|Could not read the list|Kunne ikke lese listen|Impossible de lire la liste|Liste nicht lesbar|No se pudo leer la lista|Liste okunamadı
تعذر استقبال روابط المتصفح. هل البرنامج مفتوح مرتين؟|Cannot receive browser links. Is the app open twice?|Kan ikke motta lenker fra nettleseren. Kjører appen to ganger?|Liens du navigateur non reçus. Application ouverte deux fois ?|Keine Browser-Links möglich. App doppelt geöffnet?|No se reciben enlaces. ¿Está abierta dos veces?|Tarayıcı bağlantıları alınamıyor. İki kez mi açık?
يتوفر إصدار أحدث|A newer version is available|En nyere versjon finnes|Nouvelle version disponible|Neuere Version verfügbar|Hay una versión nueva|Yeni sürüm var
محدّث|Up to date|Oppdatert|À jour|Aktuell|Actualizado|Güncel
لم يُنشر على GitHub بعد|Not published on GitHub yet|Ikke publisert på GitHub ennå|Pas encore publié sur GitHub|Noch nicht auf GitHub|Aún no publicado en GitHub|Henüz GitHub'da değil
غير مثبت|not installed|ikke installert|non installé|nicht installiert|no instalado|kurulu değil
تحديث أداة الفيديو تلقائياً|Update the video engine automatically|Oppdater videoverktøyet automatisk|Mettre à jour l’outil vidéo automatiquement|Videowerkzeug automatisch aktualisieren|Actualizar la herramienta de vídeo automáticamente|Video aracını otomatik güncelle
يتصل البرنامج بالإنترنت للتحديثات وأدوات الفيديو، ولا يجمع بياناتك|The app goes online for updates and video tools, and does not collect your data.|Programmet går på nett for oppdateringer og videoverktøy, og samler ikke inn data.|L’application se connecte pour les mises à jour et outils vidéo, sans collecter vos données.|Die App geht für Updates und Videowerkzeuge online und sammelt keine Daten.|La app se conecta para actualizaciones y herramientas de vídeo, y no recopila datos.|Uygulama güncellemeler ve video araçları için internete bağlanır, verilerinizi toplamaz.
يمكن إيقاف التحديث التلقائي من الإعدادات|Automatic updating can be turned off in Settings.|Automatisk oppdatering kan slås av i Innstillinger.|La mise à jour automatique se désactive dans les Paramètres.|Automatische Updates lassen sich in den Einstellungen abschalten.|La actualización automática se desactiva en Ajustes.|Otomatik güncelleme Ayarlar’dan kapatılabilir.
تم تنزيل التحديث. أغلق البرنامج من «خروج» ثم افتحه.|Update downloaded. Close the program with Exit, then open it again.|Oppdateringen er lastet ned. Avslutt programmet og åpne det igjen.|Mise à jour téléchargée. Quittez le programme puis rouvrez-le.|Update heruntergeladen. Programm beenden und neu öffnen.|Actualización descargada. Sal del programa y ábrelo de nuevo.|Güncelleme indirildi. Programdan çıkıp yeniden açın.
إلغاء التثبيت|Uninstall|Avinstaller|Désinstaller|Deinstallieren|Desinstalar|Kaldır
هل تريد إلغاء تثبيت البرنامج؟|Do you want to uninstall the program?|Vil du avinstallere programmet?|Voulez-vous désinstaller le programme ?|Möchten Sie das Programm deinstallieren?|¿Quieres desinstalar el programa?|Program kaldırılsın mı?
هل تريد حذف الإعدادات وقائمة التحميلات أيضاً؟ الملفات المحمّلة تبقى|Also delete settings and the download list? Downloaded files are kept|Slette innstillinger og nedlastingsliste også? Nedlastede filer beholdes|Supprimer aussi les réglages et la liste ? Les fichiers téléchargés sont conservés|Auch Einstellungen und Downloadliste löschen? Heruntergeladene Dateien bleiben|¿Borrar también los ajustes y la lista? Los archivos descargados se conservan|Ayarlar ve indirme listesi de silinsin mi? İndirilen dosyalar kalır
تعذر إلغاء التثبيت. أغلق البرنامج ثم وافق على طلب Windows|Uninstall failed. Close the program, then accept the Windows prompt|Avinstallering mislyktes. Lukk programmet og godta Windows-forespørselen|Échec. Fermez le programme puis acceptez la demande de Windows|Fehlgeschlagen. Programm schließen und die Windows-Abfrage bestätigen|No se pudo. Cierra el programa y acepta el aviso de Windows|Başarısız. Programı kapatıp Windows istemini onaylayın
تم إلغاء التثبيت. احذف الإضافة من المتصفح أيضاً|Uninstalled. Remove the extension from your browser too|Avinstallert. Fjern også utvidelsen fra nettleseren|Désinstallé. Retirez aussi l'extension du navigateur|Deinstalliert. Entfernen Sie auch die Erweiterung im Browser|Desinstalado. Quita también la extensión del navegador|Kaldırıldı. Tarayıcıdaki eklentiyi de kaldırın
أدوات الفيديو|Video tools|Videoverktøy|Outils vidéo|Videowerkzeuge|Herramientas de vídeo|Video araçları
جاري تنزيل أدوات الفيديو، لمرة واحدة فقط|Downloading video tools, one time only|Laster ned videoverktøy, bare én gang|Téléchargement des outils vidéo, une seule fois|Videowerkzeuge werden einmalig geladen|Descargando herramientas de vídeo, solo una vez|Video araçları yalnızca bir kez indiriliyor
أدوات الفيديو جاهزة|Video tools are ready|Videoverktøyene er klare|Les outils vidéo sont prêts|Videowerkzeuge sind bereit|Las herramientas de vídeo están listas|Video araçları hazır
تعذر تنزيل أدوات الفيديو. تحقق من الإنترنت|Could not download video tools. Check your internet connection|Kunne ikke laste ned videoverktøy. Sjekk internett|Échec du téléchargement. Vérifiez la connexion|Download fehlgeschlagen. Internetverbindung prüfen|No se pudieron descargar. Revisa la conexión|İndirilemedi. İnternet bağlantısını kontrol edin
إخفاء|Hide|Skjul|Masquer|Ausblenden|Ocultar|Gizle
إعادة المحاولة|Retry|Prøv igjen|Réessayer|Erneut versuchen|Reintentar|Yeniden dene
فتح بواسطة|Open with|Åpne med|Ouvrir avec|Öffnen mit|Abrir con|Birlikte aç
اسحب الملف من هنا|Drag the file from here|Dra filen herfra|Faites glisser le fichier d'ici|Datei von hier ziehen|Arrastra el archivo desde aquí|Dosyayı buradan sürükleyin
الفئة|Category|Kategori|Catégorie|Kategorie|Categoría|Kategori
الوصف|Description|Beskrivelse|Description|Beschreibung|Descripción|Açıklama
تذكر هذا المجلد لهذه الفئة|Remember this folder for this category|Husk denne mappen for kategorien|Mémoriser ce dossier pour la catégorie|Diesen Ordner für die Kategorie merken|Recordar esta carpeta para la categoría|Bu klasörü bu kategori için hatırla
نافذة معلومات التحميل قبل البدء|Show download info before starting|Vis nedlastingsinfo før start|Afficher les infos avant de télécharger|Download-Info vor dem Start anzeigen|Mostrar información antes de descargar|Başlamadan önce indirme bilgisini göster
هذا الرابط موجود في القائمة|This link is already in the list|Lenken finnes allerede i listen|Ce lien est déjà dans la liste|Dieser Link ist bereits in der Liste|Este enlace ya está en la lista|Bu bağlantı zaten listede
"""

HELP = {
    "ar": "• انسخ رابطاً ثم «إضافة رابط» (Ctrl+N).\n• اضغط الزر العائم فوق الفيديو في المتصفح.\n• الزر الأيمن على ملف يعرض خياراته.\n• Ctrl+F للبحث، F3 للتالي.\n• X يخفي النافذة، والخروج من قائمة المهام.",
    "en": "• Copy a link, then Add URL (Ctrl+N).\n• Use the floating button on videos in the browser.\n• Right-click a file for options.\n• Ctrl+F finds, F3 finds next.\n• X hides the window; Exit is in the Tasks menu.",
    "no": "• Kopier en lenke, velg Legg til URL (Ctrl+N).\n• Bruk den flytende knappen på videoer.\n• Høyreklikk en fil for valg.\n• Ctrl+F søker, F3 søker neste.\n• X skjuler vinduet; Avslutt ligger under Oppgaver.",
    "fr": "• Copiez un lien puis Ajouter une URL (Ctrl+N).\n• Bouton flottant sur les vidéos.\n• Clic droit sur un fichier pour les options.\n• Ctrl+F rechercher, F3 suivant.\n• X masque la fenêtre ; Quitter est dans Tâches.",
    "de": "• Link kopieren, dann URL hinzufügen (Ctrl+N).\n• Schwebende Schaltfläche auf Videos nutzen.\n• Rechtsklick auf Datei für Optionen.\n• Ctrl+F sucht, F3 weiter.\n• X blendet aus; Beenden unter Aufgaben.",
    "es": "• Copia un enlace y Añadir URL (Ctrl+N).\n• Usa el botón flotante en los vídeos.\n• Clic derecho en un archivo para opciones.\n• Ctrl+F busca, F3 siguiente.\n• X oculta la ventana; Salir está en Tareas.",
    "tr": "• Bağlantıyı kopyalayıp URL ekle (Ctrl+N).\n• Videolardaki yüzen düğmeyi kullanın.\n• Seçenekler için dosyaya sağ tıklayın.\n• Ctrl+F arar, F3 sonrakini bulur.\n• X pencereyi gizler; Çıkış Görevler menüsünde.",
}

WORDS = {}
for line in TABLE.strip().splitlines():
    key, *values = line.split("|")
    WORDS[key] = dict(zip(ORDER, values, strict=True))

CONFIG = os.path.join(os.path.expanduser("~"), ".sahab_config.json")
try:
    with open(CONFIG, encoding="utf-8") as f:
        LANG = json.load(f).get("lang", "ar")
except (OSError, ValueError):
    LANG = "ar"
if LANG not in LANGS:
    LANG = "ar"
RTL = LANG == "ar"


def T(text):
    return WORDS.get(text, {}).get(LANG, text)
