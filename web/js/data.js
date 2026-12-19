/* Məlumat qatı.
   KATALOQ: bilik bazasından (mənbə kodları ilə). DEMO: açıq şəkildə işarələnmiş nümunə məlumat (API gəldikdə dəyişdirilir). */
window.Data = (() => {
  // Əlavə internet paketləri (NET-*). buy=true: çatda/simulyatorda aktivləşdirilə bilər (HP-02)
  const PACKS = [
    {id:"NET-09", name:"Həftəlik 2 GB", type:"pack", gb:2, days:7, q:400, code:"*100*2000#", buy:true, renew:true, note:"Korporativ abunəçilər ala bilməz."},
    {id:"NET-01", name:"3 GB", type:"pack", gb:3, days:28, q:900, code:"*100*3#", buy:true, renew:true},
    {id:"NET-02", name:"6 GB", type:"pack", gb:6, days:28, q:1200, code:"*100*6#", buy:true, renew:true},
    {id:"NET-03", name:"12 GB", type:"pack", gb:12, days:28, q:1900, code:"*100*12#", renew:true},
    {id:"NET-04", name:"30 GB", type:"pack", gb:30, days:28, q:2900, code:"*100*30#", renew:true},
    {id:"NET-05", name:"56 GB", type:"pack", gb:56, days:28, q:3900, code:"*100*56#", renew:true},
    {id:"NET-12", name:"Günlük 350 MB", type:"daily", gb:0.35, days:1, q:99, code:"*100*350#", renew:true},
    {id:"NET-13", name:"Günlük 1,5 GB", type:"daily", gb:1.5, days:1, q:199, code:"*100*24#", renew:true},
  ];
  // Əsas tariflər (DM-*, PP-*): dəqiqə və SMS də var
  const TARIFFS = [
    {id:"DM-01", name:"DigiMax Günlük", type:"tariff", gb:0.3, min:30, sms:15, days:1, q:100, code:"*750*4*200#"},
    {id:"DM-02", name:"DigiMax Həftəlik", type:"tariff", gb:1, min:100, sms:50, days:7, q:400, code:"*750*4*201#"},
    {id:"DM-03", name:"DigiMax 3 GB", type:"tariff", gb:3, min:200, sms:100, days:14, q:800, code:"*750*4*203#"},
    {id:"DM-04", name:"DigiMax 5 GB", type:"tariff", gb:5, min:300, sms:150, days:28, q:1200, code:"*750*4*205#"},
    {id:"DM-05", name:"DigiMax 10 GB", type:"tariff", gb:10, min:600, sms:300, days:28, q:1800, code:"*750*4*210#"},
    {id:"DM-06", name:"DigiMax 25 GB", type:"tariff", gb:25, min:1500, sms:500, days:28, q:3000, code:"*750*4*225#"},
    {id:"PP-01", name:"Premium+ 60 GB", type:"tariff", gb:60, min:3000, sms:1500, days:28, q:6000, code:"*750*4*160#"},
    {id:"PP-02", name:"Premium+ 100 GB", type:"tariff", gb:100, min:5000, sms:2500, days:28, q:9000, code:"*750*4*1100#"},
  ];
  const ALL = [...PACKS, ...TARIFFS];
  const byId = id => ALL.find(x => x.id === id);

  // DEMO: sınaq hesablarına bağlı nümunə müştərilər (adlar və nömrələr uydurmadır)
  const PERSONAS = [
    {fixture:"split", name:"Leyla Məmmədova", phone:"+994 50 2•• •• 41", desc:"6 AZN balans + 5 AZN pulqabı"},
    {fixture:"standard", name:"Rəşad Əliyev", phone:"+994 51 7•• •• 08", desc:"15 AZN balans"},
    {fixture:"weekly", name:"Günay Həsənova", phone:"+994 55 3•• •• 92", desc:"Aktiv həftəlik paket"},
    {fixture:"used95", name:"Elvin Quliyev", phone:"+994 70 5•• •• 17", desc:"6 GB paket, 95% istifadə"},
    {fixture:"blocked", name:"Nigar İsmayılova", phone:"+994 77 6•• •• 30", desc:"Birtərəfli bağlı xətt"},
    {fixture:"wallet", name:"Orxan Babayev", phone:"+994 50 9•• •• 64", desc:"Yalnız pulqabı"},
    {fixture:"lost_once", name:"Səbinə Rzayeva", phone:"+994 55 1•• •• 85", desc:"Bərpa testi (503)"},
    {fixture:"reject_once", name:"Tural Nəsirov", phone:"+994 51 4•• •• 23", desc:"İlk alış rədd olunur"},
    {fixture:"offline", name:"Aytən Kərimova", phone:"+994 70 2•• •• 59", desc:"Rominq bağlı"},
    {fixture:"low", name:"Kamran Sultanov", phone:"+994 77 8•• •• 11", desc:"Cəmi 3,99 AZN"},
  ];
  const persona = fx => PERSONAS.find(p => p.fixture === fx) || PERSONAS[0];

  // DEMO: əməkdaş panelində nümunə söhbətlər (real portal söhbətləri bunların yanında göstərilir)
  const DEMO_CONVS = [
    {id:"demo-1", demo:true, name:"Fərid Abbasov", phone:"+994 50 3•• •• 77", tariff:"DM-04", status:"open", priority:"high", assignee:null, unread:true,
     ts:"09:42", msgs:[["user","Salam, dünən 6 GB paket aldım, amma internet işləmir."],["bot","Aktivləşmə barədə təsdiq SMS-i gəlibmi? İnternetdən SMS gəldikdən sonra istifadə etmək lazımdır (NET-27)."],["user","SMS gəlib, yenə işləmir. Operatorla danışmaq istəyirəm."]],
     notes:[]},
    {id:"demo-2", demo:true, name:"Aysel Hüseynova", phone:"+994 55 8•• •• 04", tariff:"DM-03", status:"pending", priority:"normal", assignee:"Nərmin", unread:false,
     ts:"Dünən", msgs:[["user","Xaricdə SMS gəlmir, kod lazımdır."],["bot","Rominq aktivdirsə, şəbəkəni əl ilə seçin və tərəfdaş operatora qoşulun (ROAM-02)."],["user","Gürcüstandayam, rominq aktivdir."]],
     notes:[{t:"Dünən 18:10", author:"Nərmin", text:"Abunəçi Gürcüstanda. ROAM-04-ə baxmaq lazımdır."}]},
    {id:"demo-3", demo:true, name:"Murad Cəfərov", phone:"+994 70 1•• •• 66", tariff:"DM-05", status:"resolved", priority:"low", assignee:"Nərmin", unread:false,
     ts:"17 dek", msgs:[["user","Həftəlik paketin yenilənməsini necə dayandırım?"],["bot","*100*00# yığın və ya 2525-ə “2000-” göndərin. Qalan trafik 7 gün bitənədək qalır (NET-10)."],["user","Təşəkkürlər, oldu."]],
     notes:[]},
  ];
  // DEMO: analitika üçün nümunə trend (real API yoxdur)
  const DEMO_TREND = {days:["13.12","14.12","15.12","16.12","17.12","18.12","19.12"], conv:[38,42,35,51,47,44,0], ai:[24,29,22,33,31,30,0]};
  return {PACKS, TARIFFS, ALL, byId, PERSONAS, persona, DEMO_CONVS, DEMO_TREND};
})();
