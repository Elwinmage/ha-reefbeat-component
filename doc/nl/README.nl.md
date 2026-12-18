# Red Sea (ReefBeat devices) 🐠
> Onderdeel van het **[ReefTech Project-ecosysteem](https://elwinmage.github.io/reeftank/)**
>
> <a href="https://elwinmage.github.io/elwintech/nl/"><img src="https://raw.githubusercontent.com/Elwinmage/elwintech/main/assets/icones/ha-house-view-component.webp" height="24" align="absmiddle" alt="ElwinTech" /></a> ReefTech is het aquariumdeel van [**ElwinTech**](https://elwinmage.github.io/elwintech/nl/) — het hele huis in Home Assistant, met zijn geanimeerde 3D-weergave.
<p align="center">
  <img src="../../icon.png" width="50%"/>
</p>

[![Marketplace Badge](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg?style=flat-square)](https://github.com/hacs/default)
[![IoT Class](https://img.shields.io/badge/IoT%20Class-Local%20Polling-green?style=flat-square)](https://developers.home-assistant.io/docs/architecture_index/#branding)
![Installations](https://img.shields.io/badge/dynamic/json?label=Active%20Installs&query=estimated&url=https%3A%2F%2Fraw.githubusercontent.com%2FElwinmage%2Fha-reefbeat-component%2Fmain%2Fbadges%2Fstats.json&color=CE1126&logo=home-assistant)
[![GH-release](https://img.shields.io/github/v/release/Elwinmage/ha-reefbeat-component.svg?style=flat-square)](https://github.com/Elwinmage/ha-reefbeat-component/releases)

[![Ruff Status](https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/main.yml/badge.svg)](https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/main.yml)
[![HA & HACS Validation](https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/hass_and_hacs.yml/badge.svg)](https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/hass_and_hacs.yml)
[![Coverage](../../badges/coverage.svg)](https://app.codecov.io/gh/Elwinmage/ha-reefbeat-component)
[![GH-code-size](https://img.shields.io/github/languages/code-size/Elwinmage/ha-reefbeat-component.svg?color=red&style=flat-square)](https://github.com/Elwinmage/ha-reefbeat-component)

[![GitHub Clones](https://img.shields.io/badge/dynamic/json?color=success&label=clones&query=count&url=https://gist.githubusercontent.com/Elwinmage/cd478ead8334b09d3d4f7dc0041981cb/raw/clone.json&logo=github)](https://github.com/MShawon/github-clone-count-badge)
[![BuyMeCoffee][buymecoffeebadge]][buymecoffee]

# Supported Languages: [<img src="https://flagicons.lipis.dev/flags/4x3/fr.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/fr/README.fr.md) [<img src="https://flagicons.lipis.dev/flags/4x3/gb.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/README.md) [<img src="https://flagicons.lipis.dev/flags/4x3/es.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/es/README.es.md) [<img src="https://flagicons.lipis.dev/flags/4x3/de.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/de/README.de.md) [<img src="https://flagicons.lipis.dev/flags/4x3/pl.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/pl/README.pl.md) [<img src="https://flagicons.lipis.dev/flags/4x3/pt.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/pt/README.pt.md) [<img src="https://flagicons.lipis.dev/flags/4x3/it.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/it/README.it.md) [<img src="https://flagicons.lipis.dev/flags/4x3/nl.svg" width="5%"/>](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/nl/README.nl.md)

Om ons te helpen met vertalen, volgt u deze [handleiding](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/TRANSLATION.md).

# Overzicht
***Lokaal beheer (zonder cloud) van RedSea Reefbeat-apparaten in HomeAssistant: ReefATO+, ReefControl, ReefControl-Power, ReefDose, ReefLed, ReefMat, ReefRun en ReefWave***

Naast de bediening van de apparaten biedt de integratie [doseerregeling](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefdose.md#dose-regulation) voor de ReefDose (geassisteerd doseren op basis van uw testresultaten, pekel geregeld op het zoutgehalte) en een experimentele [Poseidon-modus](../en/poseidon.md#poseidon-mode) (een lokaal relais tussen de apparaten en de Red Sea-cloud dat het grootste deel van het pollen vervangt door wat de apparaten zelf doorsturen).

> De pagina's per apparaat zijn nog niet in het Nederlands vertaald: de links op deze pagina leiden naar de Engelse versie.

<!-- generated:demo-videos:start -->

## 🎬 Demovideo's

<table>
<tr>
<td><a href="https://www.youtube.com/watch?v=Qee5LH0T9wQ"><img src="https://img.youtube.com/vi/Qee5LH0T9wQ/0.jpg" alt="ReefDose-demo" width="300"/></a><br/><em>ReefDose-demo</em></td>
<td><a href="https://www.youtube.com/watch?v=yyNyUSitb1E"><img src="https://img.youtube.com/vi/yyNyUSitb1E/0.jpg" alt="ReefMat-demo" width="300"/></a><br/><em>ReefMat-demo</em></td>
</tr>
<tr>
<td><a href="https://www.youtube.com/watch?v=Xxv38OPqiGI"><img src="https://img.youtube.com/vi/Xxv38OPqiGI/0.jpg" alt="ReefRun-demo" width="300"/></a><br/><em>ReefRun-demo</em></td>
<td><a href="https://www.youtube.com/watch?v=2R0DHp2eqT4"><img src="https://img.youtube.com/vi/2R0DHp2eqT4/0.jpg" alt="ReefATO+-demo" width="300"/></a><br/><em>ReefATO+-demo</em></td>
</tr>
<tr>
<td><a href="https://www.youtube.com/watch?v=voFobfc7Slk"><img src="https://img.youtube.com/vi/voFobfc7Slk/0.jpg" alt="ReefControl- & ReefControl-Power-demo" width="300"/></a><br/><em>ReefControl- & ReefControl-Power-demo</em></td>
<td><a href="https://www.youtube.com/watch?v=pA49z8QjTN4"><img src="https://img.youtube.com/vi/pA49z8QjTN4/0.jpg" alt="ReefLed-demo" width="300"/></a><br/><em>ReefLed-demo</em></td>
</tr>
<tr>
<td><a href="https://www.youtube.com/watch?v=sYVeE0zV3eo"><img src="https://img.youtube.com/vi/sYVeE0zV3eo/0.jpg" alt="ReefWave-demo" width="300"/></a><br/><em>ReefWave-demo</em></td>
</tr>
</table>

<!-- generated:demo-videos:end -->

<!-- ecosystem:start -->

## Verwante projecten

De ReefTech-projecten grijpen in elkaar: de integraties brengen uw apparatuur in Home Assistant, de kaart toont en bedient ze, en de back-up houdt alles draaiend tijdens een stroomuitval. Elk werkt ook op zichzelf.

<p align="center"><a href="https://elwinmage.github.io/reeftank/"><img src="https://raw.githubusercontent.com/Elwinmage/reeftank/main/assets/flower/ecosystem-flower.png" width="480" alt="ReefTech project ecosystem" /></a></p>

<table>
  <tr>
    <th width="100px"></th>
    <th>Project</th>
    <th>Rol</th>
    <th>Werkt samen met</th>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-reefbeat-component/main/icon.png" width="64" alt="ha-reefbeat-component" /></td>
    <td>🐠<br /><b>ha-reefbeat-component</b><br /><i>(deze repository)</i></td>
    <td>Red Sea ReefBeat-apparaten, lokaal aangestuurd zonder cloud: ReefATO+, ReefControl, ReefControl-Power, ReefDose, ReefLed, ReefMat, ReefRun en ReefWave.<br />blueprint met meldingen voor afwijkende modi, kalibraties en lage accu. <a href="https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://raw.githubusercontent.com/Elwinmage/ha-reefbeat-component/refs/heads/main/blueprints/automation/redsea_alerts.en.yaml"><img src="https://my.home-assistant.io/badges/blueprint_import.svg" alt="Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled." /></a></td>
    <td>ha-reef-card</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-aquamedic-component/main/icon.png" width="64" alt="ha-aquamedic-component" /></td>
    <td>🌊<br /><a href="https://github.com/Elwinmage/ha-aquamedic-component"><b>ha-aquamedic-component</b></a></td>
    <td>Aqua Medic-pompen via de Gizwits-cloud-API: EcoDrift- en SmartDrift-stromingspompen, DC Runner opvoer- en afschuimerpompen, Reefdoser EVO 1, EVO 3 en EVO 5 doseerpompen.</td>
    <td>ha-reef-card</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-vson-component/main/icon.png" width="64" alt="ha-vson-component" /></td>
    <td>🐟<br /><a href="https://github.com/Elwinmage/ha-vson-component"><b>ha-vson-component</b></a></td>
    <td>VSON automatische voederautomaten via de VSON-cloud-API: de WP8621-voederautomaat (voeren, accu, waarschuwing bij weinig voer) en generieke detectie van elk ander VSON-apparaat. De WP8621 kan ook volledig lokaal draaien op ESPHome.</td>
    <td>ha-reef-card</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-reef-maintenance-component/main/icon.png" width="64" alt="ha-reef-maintenance-component" /></td>
    <td>🐙<br /><a href="https://github.com/Elwinmage/ha-reef-maintenance-component"><b>ha-reef-maintenance-component</b></a></td>
    <td>Schoonmaak- en slijtageopvolging voor apparatuur die Home Assistant niet kan uitlezen: stromingspompen, opvoerpompen, eiwitafschuimers, reactoren, alles wat u met de hand onderhoudt.</td>
    <td>ha-reef-card</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-reef-card/main/icon.png" width="64" alt="ha-reef-card" /></td>
    <td>🪸<br /><a href="https://github.com/Elwinmage/ha-reef-card"><b>ha-reef-card</b></a></td>
    <td>Interactieve grafische weergave van elk apparaat op uw dashboard, en de enige manier om geavanceerde schema's te bewerken. Leest de drie integraties via het gedeelde <code>reef_role</code>-contract, zonder configuratie aan de kaartzijde. Tekent ook de energiestromen van reefbeatEnergyBackup. De aquariumkaart brengt uw bak tot leven met ha-reeftank-component.</td>
    <td>alle vier de integraties, en ha-reeftank-component voor het aquarium</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-reeftank-component/main/icon.png" width="64" alt="ha-reeftank-component" /></td>
    <td>🐟<br /><a href="https://github.com/Elwinmage/ha-reeftank-component"><b>ha-reeftank-component</b></a></td>
    <td>Een levend beeld van uw bak op het dashboard: uw foto, verlicht door uw echte lampen, met geanimeerde vissen en koralen, en uw apparaten en entiteiten erop. Bewaart de aquaria en hun bezetting, legt de voederingen vast.</td>
    <td>ha-reef-card</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/reeftank-catalog/main/icon.png" width="64" alt="reeftank-catalog" /></td>
    <td>🐡<br /><a href="https://github.com/Elwinmage/reeftank-catalog"><b>reeftank-catalog</b></a></td>
    <td>Vissen, koralen en texturen van de aquariumkaart, gedownload en bijgehouden door ha-reeftank-component.</td>
    <td>ha-reeftank-component</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/reef-colorimeter/main/icon.png" width="64" alt="reef-colorimeter" /></td>
    <td>🧪<br /><a href="https://github.com/Elwinmage/reef-colorimeter"><b>reef-colorimeter</b></a></td>
    <td>Een 3D-geprinte kamer en een ESP32-S3-camera die colorimetrische watertests (nitraat, nitriet, jodium…) lezen in plaats van het oog, zelfstandig of vanuit Home Assistant. Waarden vastgelegd in ha-reeftank-component, met hun trend en de dosis die een ReefDose of Reefdoser EVO in geassisteerd doseren ervan voorstelt, toegepast na uw ja.</td>
    <td>ha-reeftank-component, en ha-reefbeat-component of ha-aquamedic-component voor geassisteerd doseren</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/ha-reef-blueprints/main/icon.png" width="64" alt="ha-reef-blueprints" /></td>
    <td>🐬<br /><a href="https://github.com/Elwinmage/ha-reef-blueprints"><b>ha-reef-blueprints</b></a></td>
    <td>Automatiserings-blueprints voor het hele ecosysteem: achterstallig onderhoud gevonden via het <code>reef_role</code>-contract, apparaten die onbereikbaar zijn geworden, een periodieke verwarmertest en relaisbewaking. Acht talen.</td>
    <td>alle vier de integraties</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Elwinmage/reefbeatEnergyBackup/main/icon.png" width="64" alt="reefbeatEnergyBackup" /></td>
    <td>⚡<br /><a href="https://github.com/Elwinmage/reefbeatEnergyBackup"><b>reefbeatEnergyBackup</b></a></td>
    <td>Accuback-up bij stroomuitval. Een 24V LiFePO₄-pakket aangestuurd door een Raspberry Pi, met de pompsnelheid die geleidelijk zakt met de laadtoestand.</td>
    <td>zelfstandig, of samen met ha-reefbeat-component en ha-reef-card</td>
  </tr>
</table>

Alles staat samen gedocumenteerd op de [ReefTech-projectpagina](https://elwinmage.github.io/reeftank/).

<!-- ecosystem:end -->

> [!TIP]
> De lijst met geplande uitbreidingen vindt u [hier](https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is%3Aissue%20state%3Aopen%20label%3Aenhancement)<br />
> De lijst met bugs vindt u [hier](https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is%3Aissue%20state%3Aopen%20label%3Abug)<br />

***Hebt u andere sensoren of actuatoren nodig, neem dan gerust [hier](https://github.com/Elwinmage/ha-reefbeat-component/discussions) contact met mij op.***

> [!IMPORTANT]
> Staan uw apparaten niet in hetzelfde subnet als uw Home Assistant, [lees dan dit](#mijn-apparaat-wordt-niet-gedetecteerd).

> [!CAUTION]
> ⚠️ Dit is geen officiële repository van RedSea. Gebruik op eigen risico.⚠️

# Compatibiliteit

> ✅ Ondersteund &nbsp;|&nbsp; 🚧 In ontwikkeling &nbsp;|&nbsp; 🧪 Niet getest (werkt mogelijk) &nbsp;|&nbsp; ❌ Nog niet ondersteund
>
> Hebt u een apparaat met 🧪? Bevestig [hier](https://github.com/Elwinmage/ha-reefbeat-component/discussions/8) dat het werkt.
<table>
<th>
<td colspan="2"><b>Model</b></td>
<td colspan="2"><b>Status</b></td>
<td><b><a href="https://github.com/Elwinmage/reefbeatEnergyBackup">EnergyBackup</a></b></td>
<td><b>Issues</b> <br/>📆(Gepland) <br/> 🐛(Bugs)</td>
</th>
<tr>
<td><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefato.md#reefato">ReefATO+</a></td>
<td colspan="2">RSATO+</td><td>✅ </td>
<td width="200px"><img src="../img/RSATO+.png"/></td>
<td align="center">–</td>
<td>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsato,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsato,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td rowspan="2"><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefcontrol.md#reefcontrol">ReefControl</a></td>
<td colspan="2">RSCONTROLPRO</td><td>✅</td>
<td width="200px"><img src="../img/RSCONTROLPRO.png"/></td>
<td align="center" rowspan="2">–</td>
<td rowspan="2">
  <a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rscontrol,all label:enhancement" style="text-decoration:none">📆</a>
  <a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rscontrol,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td colspan="2">RSCONTROLLITE</td><td>🧪</td>
<td width="200px"><img src="../img/RSCONTROLLITE.png"/></td>
</tr>
<tr>
<td rowspan="2"><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefcontrol-power.md#reefcontrol-power">ReefControl-Power</a></td>
<td colspan="2">RSPOWER6</td><td>✅</td>
<td width="200px"><img src="../img/RSPOWER6.png"/></td>
<td align="center" rowspan="2">–</td>
<td rowspan="2">
  <a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rspower,all label:enhancement" style="text-decoration:none">📆</a>
  <a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rspower,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td colspan="2">RSPOWER8</td><td>🧪</td>
<td width="200px"><img src="../img/RSPOWER8.png"/></td>
</tr>
<tr>
<td rowspan="2"><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefdose.md#reefdose">ReefDose</a></td>
<td colspan="2">RSDOSE2</td>
<td>✅</td>
<td width="200px"><img src="../img/RSDOSE2.png"/></td>
<td align="center" rowspan="2">–</td>
<td rowspan="2">
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsdose,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsdose,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td colspan="2">RSDOSE4</td><td>✅ </td>
<td width="200px"><img src="../img/RSDOSE4.png"/></td>
</tr>
<tr>
<td rowspan="6"> <a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefled.md#reefled">ReefLed</a></td>
<td rowspan="3">G1</td>
<td>RSLED50</td>
<td>✅</td>
<td rowspan="3" width="200px"><img src="../img/rsled_g1.png"/></td>
<td align="center" rowspan="6">–</td>
<td rowspan="6">
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsled,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsled,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td>RSLED90</td>
<td>✅</td>
</tr>
<tr>
<td>RSLED160</td><td>✅ </td>
</tr>
<tr>
<td rowspan="3">G2</td>
<td>RSLED60</td>
<td>✅</td>
<td rowspan="3" width="200px"><img src="../img/rsled_g2.png"/></td>
</tr>
<tr>
<td>RSLED115</td><td>✅ </td>
</tr>
<tr>
<td>RSLED170</td><td>🧪</td>
</tr>
<tr>
<td rowspan="3"><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefmat.md#reefmat">ReefMat</a></td>
<td colspan="2">RSMAT250</td>
<td>✅</td>
<td rowspan="3" width="200px"><img src="../img/RSMAT.png"/></td>
<td align="center" rowspan="3">–</td>
<td rowspan="3">
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsmat,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsmat,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td colspan="2">RSMAT500</td><td>✅</td>
</tr>
<tr>
<td colspan="2">RSMAT1200</td><td>✅ </td>
</tr>
<tr>
<td><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefrun.md#reefrun">ReefRun & DC Skimmer</a></td>
<td colspan="2">RSRUN</td><td>✅</td>
<td width="200px"><img src="../img/RSRUN.png"/></td>
<td align="center">✅</td>
<td>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsrun,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rsrun,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td rowspan="2"><a href="https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefwave.md#reefwave">ReefWave (*)</a></td>
<td colspan="2">RSWAVE25</td>
<td>✅</td>
<td width="200px" rowspan="2"><img src="../img/RSWAVE.png"/></td>
<td align="center" rowspan="2">✅</td>
<td rowspan="2">
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rswave,all label:enhancement" style="text-decoration:none">📆</a>
<a href="https://github.com/Elwinmage/ha-reefbeat-component/issues?q=is:issue state:open label:rswave,all label:bug" style="text-decoration:none">🐛</a>
</td>
</tr>
<tr>
<td colspan="2">RSWAVE45</td><td>✅</td>
</tr>
</table>

(*) ReefWave-gebruikers: lees [dit](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefwave.md#reefwave)

# Inhoud
- [Installatie](#installatie)
- [Gemeenschappelijke functies](#gemeenschappelijke-functies)
- [ReefATO+](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefato.md#reefato)
- [ReefControl](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefcontrol.md#reefcontrol)
- [ReefControl-Power](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefcontrol-power.md#reefcontrol-power)
- [ReefDose](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefdose.md#reefdose)
- [ReefLED](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefled.md#reefled)
- [Virtuele LED](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/virtual-led.md#virtual-led)
- [ReefMat](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefmat.md#reefmat)
- [ReefRun](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefrun.md#reefrun)
- [ReefWave](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefwave.md#reefwave)
- [Onderhoud](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/maintenance.md#maintenance)
- [Cloud-API](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/cloud-api.md#cloud-api)
- [Poseidon-modus](../en/poseidon.md#poseidon-mode)
- [FAQ](#faq)

# Installatie

> [!NOTE]
> Sinds Home Assistant 2026.11 maakt HACS als **Marketplace** deel uit van Home Assistant (*Instellingen > Marketplace*): er valt niets te installeren, en een bestaande HACS-installatie wordt automatisch gemigreerd. Op een oudere Home Assistant werken dezelfde stappen in HACS.

## Directe installatie

Klik hier om rechtstreeks naar de repository in de Marketplace te gaan en klik op "Installeren": [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Elwinmage&repository=ha-reefbeat-component&category=integration)

Voor de bijbehorende kaart ha-reef-card, met geavanceerde en gebruiksvriendelijke functies, klikt u hier om rechtstreeks naar de repository in de Marketplace te gaan en klikt u op "Installeren": [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Elwinmage&repository=ha-reef-card&category=plugin)

## Zoeken in de Marketplace
Of zoek naar "redsea" of "reefbeat" in *Instellingen > Marketplace*.

<p align="center">
<img src="../img/hacs_search.png" alt="Image">
</p>

# Gemeenschappelijke functies

# Pictogrammen
Deze integratie levert eigen pictogrammen, bereikbaar via "redsea:icon-name":

<img src="../img/redsea-icons.png"/>

## Apparaat toevoegen
Bij het toevoegen van een nieuw apparaat hebt u 4 mogelijkheden:

<p align="center">
<img src="../img/add_devices_main.png" alt="Image">
</p>

### Cloud-API toevoegen
***Verplicht voor ReefWave als u die gesynchroniseerd wilt houden met de mobiele ReefBeat-app*** (lees [dit](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/doc/en/reefwave.md#reefwave)). <br />
***Verplicht om een melding te krijgen van een nieuwe firmwareversie*** (lees [dit](#firmware-update)).
- Gebruikersgegevens ophalen
- Aquaria ophalen
- Golvenbibliotheek ophalen
- LED-bibliotheek ophalen

<p align="center">
<img src="../img/add_devices_cloud_api.png" alt="Image">
</p>

### Automatische detectie op het privénetwerk
Staan de apparaten niet in hetzelfde netwerk, lees dan [dit](#mijn-apparaat-wordt-niet-gedetecteerd) en gebruik de ["Handmatige modus"](#handmatige-modus).
<p align="center">
<img src="../img/auto_detect.png" alt="Image">
</p>

### Handmatige modus
U kunt het IP-adres van uw apparaat invoeren, of het netwerkadres voor automatische detectie.

<p align="center">
<img src="../img/add_devices_manual.png" alt="Image">
</p>

## Apparaatconfiguratie

Klik met de rechtermuisknop op een apparaat (of open de opties ervan vanaf de pagina van de integratie) om bij de configuratie te komen. Op het eerste scherm wijzigt u hoe de integratie met het apparaat communiceert.

<p align="center">
<img src="../img/configure_device_1.png" alt="Image">
</p>

### Scan-interval van het apparaat instellen

Stel in hoe vaak (in seconden) de integratie het apparaat om nieuwe gegevens vraagt.

<p align="center">
<img src="../img/configure_device_2.png" alt="Image">
</p>

### Wi-Fi-netwerk wijzigen

U kunt een apparaat rechtstreeks vanuit Home Assistant naar een ander Wi-Fi-netwerk verplaatsen, zonder terug te gaan naar de ReefBeat-app.

Kies in het configuratiemenu van het apparaat **Wi-Fi-netwerk wijzigen**. De integratie vraagt het apparaat om naar netwerken in de buurt te zoeken en toont ze in een keuzelijst, gesorteerd op signaalsterkte. Het netwerk waarmee het apparaat nu verbonden is, is vooraf geselecteerd; hoeft u alleen het wachtwoord bij te werken, dan kunt u de selectie zo laten.

<p align="center">
<img src="../img/device_cfg.png" alt="Image">
</p>

Kies het doelnetwerk, voer het wachtwoord in en verstuur. De integratie stuurt de nieuwe inloggegevens naar het apparaat, herstart het en zoekt het daarna automatisch opnieuw op het netwerk om het IP-adres bij te werken.

<p align="center">
<img src="../img/wifi_choice.png" alt="Image">
</p>

> [!NOTE]
> Na een Wi-Fi-wijziging kan het apparaat in een ander subnet terechtkomen (bijvoorbeeld van `192.168.0.x` naar `10.0.0.x`). De integratie scant elk subnet waarmee Home Assistant rechtstreeks verbonden is. Komt het apparaat in een subnet dat Home Assistant alleen via een router kan bereiken, dan mislukt het terugvinden en wordt u gevraagd het doelsubnet handmatig in te voeren (bijvoorbeeld `10.0.0.0/24`).

## Live-update

> [!NOTE]
> U kunt kiezen of live_update_config wordt ingeschakeld of niet. In deze modus (de oude standaard) worden de configuratiegegevens voortdurend samen met de gewone gegevens opgehaald. Bij RSDOSE of RSLED kunnen deze grote HTTP-verzoeken lang duren (7–9 seconden). Soms antwoordt het apparaat niet op het verzoek; daarom is er een functie voor nieuwe pogingen ingebouwd. Is live_update_config uitgeschakeld, dan worden de configuratiegegevens alleen bij het opstarten opgehaald en wanneer u erom vraagt met de knop "Configuratie ophalen". Deze nieuwe modus is standaard actief. U kunt dit wijzigen in de configuratie van het apparaat. <p align="center">
<img src="../img/configure_device_live_update_config.png" alt="Image">
<img src="../img/fetch_config_button.png" alt="Image">
</p>

> [!NOTE]
> Elk apparaat heeft ook een knop "Gegevens ophalen". Die forceert een onmiddellijke uitlezing van de gepolde bronnen in plaats van te wachten op het volgende scan-interval, en werkt ongeacht de instelling Live-configuratie-update — anders dan "Configuratie ophalen", dat alleen de configuratiebronnen ververst.

## Berichten

De sensoren **Laatste bericht** en **Laatste alarmbericht** bewaren wat een apparaat het laatst heeft geantwoord, met de datum (attribuut `timestamp`) en de herkomst (`origin`). De actie `redsea.get_messages` geeft hun geschiedenis terug, en `redsea.clean_message` wist ze.

## Firmware-update
U kunt een melding krijgen en uw apparaat bijwerken wanneer er een nieuwe firmwareversie beschikbaar is. U hebt een actief ["Cloud API"](#cloud-api-toevoegen)-apparaat met uw inloggegevens nodig, en de schakelaar "Gebruik cloud-API" moet ingeschakeld zijn.
> [!TIP]
> De "Cloud API" is alleen nodig om het versienummer van de nieuwe release op te halen en te vergelijken met de geïnstalleerde versie. Om uw firmware bij te werken is de Cloud API niet strikt noodzakelijk.
> Gebruikt u de "Cloud API" niet (schakelaar uit of geen Cloud API-apparaat geïnstalleerd), dan krijgt u geen waarschuwing wanneer er een nieuwe versie beschikbaar is, maar u kunt nog altijd de verborgen knop "Forceer firmware update" gebruiken. Is er een nieuwe versie beschikbaar, dan wordt die geïnstalleerd.
<p align="center">
  <img src="../img/firmware_update_1.png" alt="Image">
  <img src="../img/firmware_update_2.png" alt="Image">
</p>


# FAQ

## Mijn apparaat wordt niet gedetecteerd
- Probeer de automatische detectie opnieuw te starten met de knop "Add entry" (item toevoegen). Soms antwoorden apparaten niet omdat ze bezig zijn.
- Staan uw Red Sea-apparaten niet in hetzelfde subnet als uw Home Assistant, dan mislukt de automatische detectie eerst en krijgt u daarna de mogelijkheid om het IP-adres van uw apparaat in te voeren, of het adres van het subnet waarin uw apparaten staan. Gebruik voor subnetdetectie het formaat IP/MASKER, bijvoorbeeld: 192.168.14.0/255.255.255.0.
- U kunt ook de [Handmatige modus](#handmatige-modus) gebruiken.

<p align="center">
<img src="../img/subnetwork.png" alt="Image">
</p>

## Sommige gegevens worden correct bijgewerkt, andere niet
De gegevens zijn in drie delen verdeeld: gegevens, configuratie en apparaatinformatie.
- De gegevens worden regelmatig bijgewerkt.
- De configuratiegegevens worden alleen bij het opstarten bijgewerkt en wanneer u op de knop "Configuratie ophalen" drukt.
- De apparaatinformatie wordt alleen bij het opstarten bijgewerkt.

Schakel de [Live-configuratie-update](#live-update) in om de configuratiegegevens regelmatig te laten bijwerken.

***

[buymecoffee]: https://paypal.me/Elwinmage
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=flat-square
[ruff-shield]: https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/ruff.yml/badge.svg
[ruff-link]: https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/ruff.yml
[pyright-shield]: https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/pyright.yml/badge.svg
[pyright-link]: https://github.com/Elwinmage/ha-reefbeat-component/actions/workflows/pyright.yml
[coverage-shield]: https://raw.githubusercontent.com/Elwinmage/ha-reefbeat-component/main/badges/coverage.svg
[coverage-link]: https://app.codecov.io/gh/Elwinmage/ha-reefbeat-component
