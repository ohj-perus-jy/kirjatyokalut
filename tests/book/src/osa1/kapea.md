# Kapea teksti

Lukuasetusten Kapea teksti -kytkimen koesivu (tests/test_fontmenu.py). Ei
SUMMARY.md:ssä, jotta muiden testien laskemat luvut ja lohkot eivät muutu.
Kappale on niin pitkä, että se täyttää leveän näytön koko palstan ja jakautuu
usealle riville myös silloin, kun kytkin ei ole päällä.

Toinen pitkä kappale: kytkin kaventaa koko palstan, joten myös koodilohkot,
taulukot ja laatikot kapenevat, ja pitkä koodirivi vierii omassa lohkossaan.
Tämänkin kappaleen on oltava palstaa pidempi, jotta raja näkyy.

```java,noplayground
IO.println("Koodilohko on palstan levyinen, ja näin pitkä rivi vierii kapeassa palstassa.");
```

1. Luettelon kohta ilman koodia kapenee palstan mukana, ja siksi tässäkin
   on tekstiä niin paljon, että se ei mahdu leveällä näytöllä yhdelle riville
   vaan jakautuu usealle riville kummassakin tilassa.
2. Kohta, jossa on koodia:

    ```java,noplayground
    IO.println("Luettelon sisällä oleva koodi kapenee kohdan mukana.");
    ```

!!! note "Laatikko ilman koodia"

    Laatikko, jossa ei ole koodia, kapenee palstan mukana. Tekstiä on niin
    paljon, että se ei mahdu leveällä näytöllä yhdelle riville vaan jakautuu
    usealle riville kummassakin tilassa.

!!! note "Laatikko, jossa on koodia"

    Laatikko, jossa on koodia, kapenee samoin kuin kooditon laatikko.
    Tekstiä on niin paljon, että se ei mahdu leveällä näytöllä yhdelle
    riville.

    ```java,noplayground
    IO.println("Laatikon sisällä oleva koodi kapenee laatikon mukana.");
    ```

| Sarake | Toinen sarake | Kolmas sarake |
|--------|---------------|---------------|
| Taulukko on enintään palstan levyinen | ja vierii sivusuunnassa | jos se ei mahdu |

## Lisää tekstiä

Kappaleita, jotta sivu vierii ja lukukohdan pysymistä voi mitata. Kytkimen
vaihtaminen muuttaa yläpuolisen tekstin korkeutta, ja luettavan kohdan on
pysyttävä paikallaan samaan tapaan kuin tekstin kokoa vaihdettaessa.

Kolmas pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin paljon,
että se jakautuu usealle riville ja sivun pituus muuttuu selvästi, kun rivit
lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.

Neljäs pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin paljon,
että se jakautuu usealle riville ja sivun pituus muuttuu selvästi, kun rivit
lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.

Viides pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin paljon,
että se jakautuu usealle riville ja sivun pituus muuttuu selvästi, kun rivit
lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.

Kuudes pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin paljon,
että se jakautuu usealle riville ja sivun pituus muuttuu selvästi, kun rivit
lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.

Seitsemäs pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin
paljon, että se jakautuu usealle riville ja sivun pituus muuttuu selvästi,
kun rivit lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.

Kahdeksas pitkä kappale samaa tarkoitusta varten: tekstiä on oltava niin
paljon, että se jakautuu usealle riville ja sivun pituus muuttuu selvästi,
kun rivit lyhenevät. Muuten vieritys ei muuttuisi eikä testi mittaisi mitään.
