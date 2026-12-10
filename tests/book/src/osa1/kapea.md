# Kapea teksti

Lukuasetusten Kapea teksti -kytkimen koesivu (tests/test_fontmenu.py). Ei
SUMMARY.md:ssä, jotta muiden testien laskemat luvut ja lohkot eivät muutu.
Kappale on niin pitkä, että se täyttää leveän näytön koko palstan ja jakautuu
usealle riville myös silloin, kun kytkin ei ole päällä.

Toinen pitkä kappale: kytkin rajaa leipätekstin rivit, mutta koodilohkot,
taulukot ja välilehdet pysyvät palstan levyisinä, koska kapea koodi vierisi
sivusuunnassa. Tämänkin kappaleen on oltava palstaa pidempi, jotta raja näkyy.

```java,noplayground
IO.println("Koodilohko pysyy palstan levyisenä, vaikka leipäteksti rajataan kapeammaksi.");
```

1. Luettelon kohta ilman koodia rajataan kuten kappale, ja siksi tässäkin
   on tekstiä niin paljon, että se ei mahdu leveällä näytöllä yhdelle riville
   vaan jakautuu usealle riville kummassakin tilassa.
2. Kohta, jossa on koodia, pysyy palstan levyisenä:

    ```java,noplayground
    IO.println("Luettelon sisällä oleva koodi ei kapene kytkimestä.");
    ```

!!! note "Laatikko ilman koodia"

    Laatikko, jossa ei ole koodia, kapenee tekstin mukana. Tekstiä on niin
    paljon, että se ei mahdu leveällä näytöllä yhdelle riville vaan jakautuu
    usealle riville kummassakin tilassa.

!!! note "Laatikko, jossa on koodia"

    Laatikon teksti rajataan, mutta laatikko itse pysyy palstan levyisenä,
    koska siinä on koodia. Tekstiä on niin paljon, että se ei mahdu leveällä
    näytöllä yhdelle riville.

    ```java,noplayground
    IO.println("Laatikon sisällä oleva koodi ei kapene kytkimestä.");
    ```

| Sarake | Toinen sarake | Kolmas sarake |
|--------|---------------|---------------|
| Taulukko pysyy palstan levyisenä | eikä sen solujen teksti kapene | kytkimestä |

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
