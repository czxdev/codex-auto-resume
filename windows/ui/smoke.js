(async () => {
  const wait = async () => {
    while (document.querySelector("main").hasAttribute("aria-busy")) {
      await new Promise(r => setTimeout(r, 60));
    }
    if (document.querySelector("#notice.fail")) throw Error(document.querySelector("#notice").innerText);
  };
  const click = async id => {
    const element = document.querySelector('button[data-op="'+id+'"]');
    if (!element) throw Error("Missing action " + id);
    element.click();
    await wait();
  };
  const save = async selector => {
    document.querySelector(selector).requestSubmit();
    await wait();
  };
  await wait();
  const nav = Array.from(document.querySelectorAll("nav button"), b => b.dataset.op);
  if(nav.join()!=="home,guard,sessions,settings")throw Error("navigation: "+nav);
  for (const id of ["sessions","settings","home"]) {
    await click(id);
    if (!document.querySelector('nav [data-op="'+id+'"].active') || !document.querySelector('section').children.length) throw Error(id);
  }
  await click("sessions");
  const query=document.querySelector("#query");
  query.value="Desktop integration";
  query.dispatchEvent(new Event("input",{bubbles:true}));
  if(document.querySelectorAll("#results button").length!==1) throw Error("search");
  await click("inspect");
  if(!document.querySelector("dialog").innerText.includes("30000")) throw Error("compressed session: "+document.querySelector("dialog").innerText);
  await save("dialog form");
  if ($("dialog").open) throw Error("close session details");
  await click("guard");
  const rows=document.querySelectorAll("#guard-queue [data-position]");
  rows[0].scrollIntoView({block:"center"});
  const from=rows[1].getBoundingClientRect(), to=rows[0].getBoundingClientRect();
  rows[1].dispatchEvent(new PointerEvent("pointerdown",{bubbles:true,button:0,pointerId:1,clientX:from.left+10,clientY:from.top+10}));
  window.dispatchEvent(new PointerEvent("pointermove",{bubbles:true,pointerId:1,clientX:to.left+10,clientY:to.top+10}));
  window.dispatchEvent(new PointerEvent("pointerup",{bubbles:true,pointerId:1,clientX:to.left+10,clientY:to.top+10}));
  await wait();
  await click("reload");
  if(!guardData.queue.order[0][1].endsWith("1"))throw Error("queue persistence");
  await click("queue-down");
  if(!guardData.queue.order[0][1].endsWith("0"))throw Error("queue move");
  await click("queue-start");
  if($("#guard-queue [data-position='0']").dataset.movable!=="false")throw Error("queue head");
  await click("queue-remove");
  await click("queue-remove");
  await click("queue-parallel");
  document.querySelector('[name="continuation"]').value="继续测试";
  await save("#guard-settings");
  await click("reload");
  if(document.querySelector('[name="continuation"]').value!=="继续测试")throw Error("guard settings");
  await click("settings");
  document.querySelector('[name="lang"]').value="en";
  document.querySelector('[name="theme"]').value="dark";
  await save("#prefs");
  if(document.documentElement.dataset.theme!=="dark"||document.querySelector("h1").innerText!=="Settings")throw Error("preferences");
  await click("guard");
  if($("h1").textContent!=="Auto Resume")throw Error("Auto Resume");
  await window.smokeResult("ok");
})().catch(e=>window.smokeResult(String(e)));
