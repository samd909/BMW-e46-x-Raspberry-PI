# Telefoondata-firewall

Doel: via de telefoon (Bluetooth-tethering of hotspot) mag **alleen** het adres zoeken (PDOK) naar buiten,
nooit apt, pip, git of kaart-updates. Dat staat in het OS (nftables), de app zet het alleen aan/uit.

```bash
sudo install -m 755 scripts/net/phone_firewall.sh /usr/local/sbin/bmw-phone-firewall
# dashboard-gebruiker mag alleen dit script als root draaien, zonder wachtwoord:
echo 'pi ALL=(root) NOPASSWD: /usr/local/sbin/bmw-phone-firewall' | sudo tee /etc/sudoers.d/bmw-phone-firewall
sudo chmod 440 /etc/sudoers.d/bmw-phone-firewall

# alleen bij een wifi-hotspot van de telefoon:
echo 'PHONE_PROFILE="NaamVanHetNMProfiel"' | sudo tee /etc/default/bmw-phone-firewall
sudo install -m 755 scripts/net/nm-dispatcher-bmw-phone /etc/NetworkManager/dispatcher.d/90-bmw-phone
```

Controle: `sudo bmw-phone-firewall status`. De allowlist (`ALLOW_HOSTS`, standaard `api.pdok.nl`) wordt bij elke
`apply` opnieuw opgelost. Controleer de actuele PDOK-hostnaam voordat je de geocoder (Fase 5) aanzet.
Het script is niet in de auto getest; test het eerst met een telefoon: `curl https://example.org` moet over
`bnep0` mislukken, `curl https://api.pdok.nl` mag lukken.
