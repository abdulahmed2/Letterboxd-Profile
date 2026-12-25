const ctx = document.getElementById('myChart');
const genres = JSON.parse(ctx.dataset.genres);
new Chart(ctx, {
  type: 'doughnut',
  data: {
    labels: genres.map(([name]) => name),
    datasets: [{
      data: genres.map(([, count]) => count),
      backgroundColor: [
        '#00E054', // LB Green
        '#40BCF4', // LB Blue
        '#FF8000', // LB Orange
        '#8AA8CC', // LB Light Slate
        '#445566', // LB Dark Border Slate
        '#14181C', // LB Background
      ],
      borderColor: '#2C3440',
      borderWidth: 2,
      hoverOffset: 4
    }]
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'right',
        labels: {
          color: '#8AA8CC',
          font: { family: 'Inter', size: 14 }
        }
      }
    }
  }
});
