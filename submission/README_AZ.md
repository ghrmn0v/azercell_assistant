# HackProp üçün təhvil qaydası

19 dekabr saat 22:00-dək təşkilatçının bildirdiyi qapalı kanala hər komandadan bir nəfər son faylları göndərir. Sınaq üçün əvvəlcədən göndərdiyiniz ünvan dəyişibsə, son ünvanı düzəldin.

1. T01 nümunəsini sizə verilmiş komanda kodu ilə əvəz edin. Faylı komandanızın kodu ilə, məsələn, T07.txt adı ilə UTF-8 formatında saxlayın. Dörd sahənin adını və bərabərlik işarələrini olduğu kimi saxlayın.
2. url sətrinə tam HTTPS ünvanını, məsələn, https://t07.example.org/chat yazın. Nümunədəki domen şərtidir. POST sözü, giriş kodu və ya əlavə parametr yazmayın. Bu ünvan serverinizin JSON qəbul etdiyi yerdir. Çatın veb-səhifəsi və repozitoriya ünvanı bu məqsədə uyğun deyil.
3. Komandanızın serveri təşkilatçının verdiyi HP_URL ünvanından istifadə etməlidir. Bu, hesab xidmətinin baza ünvanıdır. /account və /activate hissələrini lazımi vaxtda kodunuz əlavə edir. Əvvəlcə açıq ssenarilərlə yoxlama istəyin.
4. Öz serverinizdən istifadə edirsinizsə, nümunədəki T01.zip yerinə öz kodunuzla yaradılmış işlək arxivin adını yazın və həmin arxivi də təhvil verin. Təşkilatçıların mühitində versiyanız artıq saxlanılırsa, təşkilatçının təsdiqlədiyi identifikatoru, məsələn, hosted:deploy-271 yazın.
5. ZIP faylında tətbiqin server və interfeys kodu, modelin adı, təlimatlar, parametrlər, indekslər və ya onları təkrar yaratmaq üçün fayllar, asılılıqların versiyaları, işə salma qaydası və məxfi dəyərlərsiz konfiqurasiya nümunəsi olsun. API açarlarını, həqiqi .env faylını, giriş kodlarını, əməliyyat tarixçəsini və şəxsi məlumatları çıxarın.
6. Təşkilatçılar yoxlamanın bitdiyini bildirənədək xidmət, internet bağlantısı və lazım olan modelə giriş işlək qalsın. Saat 22:00-dan sonra məhsulu dəyişməyin. Çərşənbə günü eyni versiyanı yeni sınaq hesabı ilə göstərin.

Endpoint_Example.json faylında sorğu və cavab ayrı nümunələr kimi göstərilib. Serveriniz request_example daxilindəki dörd sahəni qəbul edir və response_example daxilindəki iki sahəni qaytarır. Nümunənin xarici obyektini göndərməyin. Test üçün təşkilatçının yaratdığı giriş kodu hər yeni mesajda dəyişir. Onu istifadəçiyə, modelə və ya xidmət jurnalına ötürməyin.
