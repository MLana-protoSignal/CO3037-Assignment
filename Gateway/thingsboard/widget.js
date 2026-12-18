self.onInit = function() {
  var ctx = self.ctx, s = ctx.$scope;
  var dead = false, active = 0, subscriptions = [];
  var settings = ctx.settings || {};
  s.node = settings.nodeName || 'Zone'; s.localAdmin = settings.localAdmin === true;
  s.status = {}; s.readings = {}; s.sampleTime = '—'; s.busy = false; s.duration = 5;
  s.revision = 0; s.crop = ''; s.soil = ''; s.stage = ''; s.crops=[]; s.soils=[]; s.stages=[]; s.charts=[]; s.events=[]; s.message=''; s.formula={}; s.formulaRevision=null;
  function refreshView(){ if(!dead) ctx.detectChanges(); }
  function nonce(){ var a=new Uint32Array(4); crypto.getRandomValues(a); return Array.from(a).map(x=>x.toString(16).padStart(8,'0')).join(''); }
  function send(method, params, done, quiet, safety) {
    if(dead || (s.busy && !safety && !quiet)) return;
    if(!ctx.controlApi || typeof ctx.controlApi.sendTwoWayCommand !== 'function'){
      s.message='RPC chưa sẵn sàng; kiểm tra thiết bị đích.'; refreshView(); return;
    }
    params=Object.assign({},params||{}, {issued_at_ms:Date.now(),nonce:nonce()});
    if(!quiet){ active++; s.busy=true; s.message='Đang gửi '+method+'…'; refreshView(); }
    function finish(){ if(!quiet){ active=Math.max(0,active-1); s.busy=active>0; } refreshView(); }
    var sub=ctx.controlApi.sendTwoWayCommand(method,params,15000).subscribe(function(r){
      if(dead) return;
      if(typeof r==='string'){ try{r=JSON.parse(r);}catch(_){r={ok:false,error:'invalid reply'};} }
      if(ctx.controlApi.completedCommand) ctx.controlApi.completedCommand();
      if(!quiet) s.message=(r && r.ok ? 'OK: ' : 'Từ chối/lỗi: ')+JSON.stringify(r);
      if(done && r && r.ok) done(r);
      finish();
    },function(err){ if(dead)return; s.status={}; s.readings={}; s.sampleTime='—'; if(!quiet)s.message='Không nhận được RPC: '+((err && err.message)||'timeout'); finish(); });
    subscriptions=subscriptions.filter(x=>!x.closed); subscriptions.push(sub);
  }
  s.report={}; s.reportEmail='';
  s.emailReport=function(method){
    send(method,{email:s.reportEmail},function(reply){
      s.report=reply; s.reportEmail=reply.email || '';
      s.message=reply.email ? 'Đã lưu địa chỉ cho Rule Chain.' : 'Báo cáo email đã tắt.';
    });
  };
  s.refresh=function(){ send('getStatus',{},function(r){
    s.status=r;
    s.readings=r.display_sample || r;
    s.sampleTime = s.readings.sample_ts ? new Date(s.readings.sample_ts).toLocaleString(undefined, {
      year: 'numeric', month: 'numeric', day: 'numeric',
      hour: 'numeric', minute: '2-digit', second: '2-digit', fractionalSecondDigits: 3
    }) : '—';
  },true); };
  s.run=function(method,params){ var safety=method==='emergencyStop'||(method==='setMode'&&params&&params.mode==='OFF');
    if(method==='pumpOn' && !confirm('Bật bơm theo thời gian đã nhập?'))return;
    send(method,params,function(){s.refresh();},false,safety);
  };
  s.loadProfile=function(){ send('getOptions',{},function(r){var o=r.options||{},p=r.profile||{};s.crops=o['crop ID']||[];s.soils=o.soil_type||[];s.stages=o['Seedling Stage']||[];s.crop=p['crop ID'];s.soil=p.soil_type;s.stage=p['Seedling Stage'];s.revision=r.revision;}); };
  s.saveProfile=function(){ send('setPlantProfile',{'crop ID':s.crop,soil_type:s.soil,'Seedling Stage':s.stage,revision:s.revision},function(r){s.revision=r.revision;s.refresh();}); };
  s.loadFormula=function(){send('getStatus',{},function(r){s.formula=Object.assign({},r.irrigation_formula);s.formulaRevision=r.config_revision;});};
  s.saveFormula=function(){if(s.formulaRevision===null)return; if(!confirm('Lưu công thức và chuyển khu vực sang OFF?'))return; send('setIrrigationFormula',{revision:s.formulaRevision,irrigation_formula:Object.assign({},s.formula)},function(r){s.formulaRevision=r.revision;s.formula=r.irrigation_formula;s.refresh();});};
  s.admin=function(method){ send(method,{},function(){s.refresh();}); };
  s.history=function(){send('getHistory',{},function(r){
    var rows=r.samples||[];
    s.charts=[['temperature','Nhiệt độ °C','#cf6c31',-40,85],['air_humidity','Độ ẩm khí %','#2673bd',0,100],['soil_moisture','Độ ẩm đất %','#24834b',0,100]].map(function(c){
      var pts=rows.map((v,i)=> (5+310*i/Math.max(1,rows.length-1)).toFixed(1)+','+(80-75*(Number(v[c[0]])-c[3])/(c[4]-c[3])).toFixed(1)).join(' ');
      return {name:c[1],color:c[2],points:pts,first:rows.length?rows[0][c[0]]:'—',last:rows.length?rows[rows.length-1][c[0]]:'—'};
    });
    s.events=(r.events||[]).slice().reverse().map(e=>({time:new Date(e.ts).toLocaleString(),type:e.body.event_type,message:e.body.event_message}));
    s.message='Đã tải '+rows.length+' mẫu và '+s.events.length+' sự kiện';
  });};
  refreshView(); s.refresh(); var timer=setInterval(function(){if(!s.busy)s.refresh();},10000);
  self.cleanup=function(){dead=true;clearInterval(timer);subscriptions.forEach(x=>x.unsubscribe());};
};
self.onDestroy=function(){if(self.cleanup)self.cleanup();};
self.typeParameters=function(){return {singleEntity:true,dataKeysOptional:true};};
